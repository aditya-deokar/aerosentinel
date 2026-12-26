from __future__ import annotations

import asyncio
from typing import Any, Literal

from app.agent.pipeline import AeroSentinelPipeline
from app.agent.summarizer import generate_session_summary
from app.alert_manager import ConnectionManager
from app.schemas import FrameInput, SessionMode, SessionRecord, TelemetryPacket

ReplayAction = Literal["start", "pause", "step", "reset"]


class ReplayController:
    """Asyncio live-replay controller streaming frames & alerts over WebSocket."""

    def __init__(
        self,
        *,
        pipeline: AeroSentinelPipeline,
        ws_manager: ConnectionManager,
        frames_by_session: dict[str, tuple[dict[str, Any], list[FrameInput], list[TelemetryPacket]]],
    ) -> None:
        self.pipeline = pipeline
        self.ws_manager = ws_manager
        self.frames_by_session = frames_by_session
        self._locks: dict[str, asyncio.Lock] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._state: dict[str, dict[str, Any]] = {}

    def _get_lock(self, session_id: str) -> asyncio.Lock:
        lock = self._locks.get(session_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[session_id] = lock
        return lock

    def get_state(self, session_id: str) -> dict[str, Any]:
        total = len(self.frames_by_session[session_id][1]) if session_id in self.frames_by_session else 0
        default = {
            "session_id": session_id,
            "status": "completed",
            "index": total,
            "total": total,
            "speed": 2,
        }
        return self._state.get(session_id, default)

    async def _reset_unlocked(self, session_id: str, speed: int | None = None) -> dict[str, Any]:
        await self._cancel_task(session_id)
        meta, frames, telemetry = self.frames_by_session[session_id]
        self.pipeline.db.reset_session(session_id)
        self.pipeline.alert_manager.reset(session_id)
        mode: SessionMode = meta.get("mode", "simulated")
        self.pipeline.db.upsert_session(
            SessionRecord(
                id=session_id,
                name=meta["name"],
                mode=mode,
                started_at=frames[0].timestamp if frames else None,
                ended_at=frames[-1].timestamp if frames else None,
                status="replaying",
            )
        )
        self.pipeline.db.insert_telemetry_batch(session_id, telemetry)
        state = {
            "session_id": session_id,
            "status": "paused",
            "index": 0,
            "total": len(frames),
            "speed": speed if speed is not None else self.get_state(session_id).get("speed", 2),
        }
        self._state[session_id] = state
        await self.ws_manager.broadcast_json("replay_state", state)
        return state

    async def _cancel_task(self, session_id: str) -> None:
        task = self._tasks.pop(session_id, None)
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _finalize_session(self, session_id: str) -> None:
        state = self._state[session_id]
        meta, frames, _telemetry = self.frames_by_session[session_id]
        state["status"] = "completed"
        summary = await asyncio.to_thread(
            generate_session_summary,
            self.pipeline.db,
            session_id,
            llm_client=self.pipeline.llm,
            persist=False,
        )
        self.pipeline.db.upsert_session(
            SessionRecord(
                id=session_id,
                name=meta["name"],
                mode=meta.get("mode", "simulated"),
                started_at=frames[0].timestamp if frames else None,
                ended_at=frames[-1].timestamp if frames else None,
                summary_one_sentence=summary.one_sentence_summary,
                briefing_bullets=summary.briefing_bullets,
                status="ready",
            )
        )
        await self.ws_manager.broadcast_json("replay_state", state)

    async def _process_next_frame(self, session_id: str) -> bool:
        state = self._state[session_id]
        _meta, frames, telemetry = self.frames_by_session[session_id]
        idx = state["index"]
        if idx >= len(frames):
            await self._finalize_session(session_id)
            return False

        frame = frames[idx]
        result = await asyncio.to_thread(
            self.pipeline.process_frame,
            frame,
            telemetry,
            session_id=session_id,
        )
        state["index"] = idx + 1

        await self.ws_manager.broadcast_json(
            "frame_processed",
            {
                "session_id": session_id,
                "frame": result.frame.model_dump(mode="json"),
                "index": state["index"],
                "total": state["total"],
            },
        )
        if result.frame.telemetry is not None:
            await self.ws_manager.broadcast_json(
                "telemetry_tick",
                {
                    "session_id": session_id,
                    "telemetry": result.frame.telemetry.model_dump(mode="json"),
                    "stale": result.frame.telemetry_stale,
                },
            )
        for alert, is_new in result.alerts:
            evt = "alert_created" if is_new else "alert_updated"
            await self.ws_manager.broadcast_json(evt, alert.model_dump(mode="json"))

        if state["index"] >= len(frames):
            await self._finalize_session(session_id)
            return False

        await self.ws_manager.broadcast_json("replay_state", state)
        return True

    async def _run_loop(self, session_id: str) -> None:
        lock = self._get_lock(session_id)
        try:
            while True:
                async with lock:
                    state = self._state.get(session_id)
                    if not state or state["status"] != "running":
                        break
                    has_more = await self._process_next_frame(session_id)
                    speed = max(1, min(5, int(state.get("speed", 2))))
                if not has_more:
                    break
                delay = max(0.2, 1.4 / speed)
                await asyncio.sleep(delay)
        except asyncio.CancelledError:
            pass

    async def control(
        self, session_id: str, action: ReplayAction, speed: int = 2
    ) -> dict[str, Any]:
        if session_id not in self.frames_by_session:
            raise KeyError(f"Replay source not found for session '{session_id}'")

        clamped_speed = max(1, min(5, int(speed)))
        lock = self._get_lock(session_id)
        async with lock:
            if action == "reset":
                return await self._reset_unlocked(session_id, speed=clamped_speed)

            if session_id not in self._state:
                _, frames, _ = self.frames_by_session[session_id]
                self._state[session_id] = {
                    "session_id": session_id,
                    "status": "completed",
                    "index": len(frames),
                    "total": len(frames),
                    "speed": clamped_speed,
                }

            state = self._state[session_id]
            state["speed"] = clamped_speed

            if action == "pause":
                state["status"] = "paused"
                await self._cancel_task(session_id)
                await self.ws_manager.broadcast_json("replay_state", state)
                return state

            if action == "step":
                await self._cancel_task(session_id)
                if state["status"] == "completed" or state["index"] >= state["total"]:
                    await self._reset_unlocked(session_id, speed=clamped_speed)
                    state = self._state[session_id]
                state["status"] = "paused"
                await self._process_next_frame(session_id)
                return state

            if action == "start":
                if state["status"] == "completed" or state["index"] >= state["total"]:
                    await self._reset_unlocked(session_id, speed=clamped_speed)
                    state = self._state[session_id]
                state["status"] = "running"
                await self.ws_manager.broadcast_json("replay_state", state)
                await self._cancel_task(session_id)
                self._tasks[session_id] = asyncio.create_task(self._run_loop(session_id))
                return state

        raise ValueError(f"Unsupported replay action: {action}")
