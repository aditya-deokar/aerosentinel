from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.agent.llm import LLMClient
from app.agent.pipeline import AeroSentinelPipeline
from app.agent.qa_agent import answer_question
from app.agent.summarizer import generate_session_summary
from app.alert_manager import AlertManager, ws_manager
from app.config import Settings, settings as default_settings
from app.db import Database, db as default_db
from app.replay import ReplayAction, ReplayController
from app.schemas import FrameInput, SearchMode, TelemetryPacket
from app.simulator import (
    InjectKind,
    build_injected_event,
    load_demo_session,
    load_zones,
)

DATA_DIR = Path(__file__).resolve().parent / "data"
AERIAL_PRECOMPUTED_PATH = DATA_DIR / "aerial_precomputed.json"
EXPERIMENTS_PATH = DATA_DIR / "experiment_results.json"


class AskRequest(BaseModel):
    question: str


class InjectRequest(BaseModel):
    kind: InjectKind


class ReplayRequest(BaseModel):
    action: ReplayAction
    speed: int = 2


class AckRequest(BaseModel):
    acknowledged: bool | None = None


def _load_aerial_session(
    path: Path = AERIAL_PRECOMPUTED_PATH,
) -> tuple[dict[str, Any], list[FrameInput], list[TelemetryPacket]] | None:
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    meta: dict[str, Any] = raw["session"]
    frames = [
        FrameInput(**{k: v for k, v in item.items() if k in FrameInput.model_fields})
        for item in raw["frames"]
    ]
    telemetry = [
        TelemetryPacket(**item["telemetry"])
        for item in raw["frames"]
        if item.get("telemetry") is not None
    ]
    return meta, frames, telemetry


def create_app(
    *,
    database: Database | None = None,
    cfg: Settings | None = None,
    auto_seed: bool = True,
) -> FastAPI:
    active_cfg = cfg or default_settings
    active_db = database or default_db
    zones = load_zones()
    llm_client = LLMClient(cfg=active_cfg)
    alert_mgr = AlertManager(database=active_db, cfg=active_cfg)
    pipeline = AeroSentinelPipeline(
        database=active_db,
        alert_manager=alert_mgr,
        zones=zones,
        cfg=active_cfg,
        llm_client=llm_client,
    )

    demo_meta, demo_frames, demo_tel, _demo_gt = load_demo_session()
    replay_sources: dict[str, tuple[dict[str, Any], list[FrameInput], list[TelemetryPacket]]] = {
        demo_meta["id"]: (demo_meta, demo_frames, demo_tel)
    }
    aerial_bundle = _load_aerial_session()
    if aerial_bundle is not None:
        a_meta, a_frames, a_tel = aerial_bundle
        replay_sources[a_meta["id"]] = (a_meta, a_frames, a_tel)

    replay = ReplayController(
        pipeline=pipeline,
        ws_manager=ws_manager,
        frames_by_session=replay_sources,
    )
    inject_seq: dict[str, int] = {}

    def seed_default_sessions() -> None:
        active_db.init_db()
        for sid, (meta, frames, telemetry) in replay_sources.items():
            existing = active_db.get_session(sid)
            if existing is not None and len(active_db.list_frames(sid)) > 0:
                continue
            # Use fast deterministic fallback on cold boot so Render/Railway starts in < 2s
            pipeline.process_session(
                session_id=sid,
                session_name=meta["name"],
                mode=meta.get("mode", "simulated"),
                frames=frames,
                telemetry_stream=telemetry,
                llm_mode="fallback",
                reset=True,
            )
            generate_session_summary(
                active_db,
                sid,
                llm_client=llm_client,
                mode_override="fallback",
                persist=True,
            )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        active_db.init_db()
        if auto_seed:
            seed_default_sessions()
        yield

    app = FastAPI(
        title="AeroSentinel API",
        description="Agentic AI Drone Security Analyst backend (FlytBase Hiring Assignment).",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=active_cfg.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _require_session(session_id: str):
        rec = active_db.get_session(session_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
        return rec

    # ------------------------------------------------------------------
    # Health, Zones, Sessions
    # ------------------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": active_cfg.app_name,
            "env": active_cfg.app_env,
            "llm_mode": active_cfg.llm_mode,
            "gemini_configured": active_cfg.gemini_configured,
            "sessions_count": len(active_db.list_sessions()),
            "db": "sqlite" if active_db.is_sqlite else "postgres",
        }

    @app.get("/api/zones")
    def get_zones() -> dict[str, Any]:
        return {"zones": zones}

    @app.get("/api/sessions")
    def list_sessions() -> dict[str, Any]:
        sessions = active_db.list_sessions()
        items: list[dict[str, Any]] = []
        for s in sessions:
            frames = active_db.list_frames(s.id)
            alerts = active_db.list_alerts(s.id)
            entities = active_db.list_entities(s.id)
            items.append(
                {
                    **s.model_dump(mode="json"),
                    "frame_count": len(frames),
                    "alert_count": len(alerts),
                    "critical_alert_count": sum(1 for a in alerts if a.severity == "CRITICAL"),
                    "entity_count": len(entities),
                    "replay_state": replay.get_state(s.id),
                }
            )
        return {"sessions": items}

    @app.get("/api/sessions/{session_id}/summary")
    def get_summary(
        session_id: str,
        refresh: bool = Query(default=False),
    ) -> dict[str, Any]:
        rec = _require_session(session_id)
        if refresh or not rec.summary_one_sentence:
            summary = generate_session_summary(
                active_db, session_id, llm_client=llm_client, persist=True
            )
            return summary.model_dump(mode="json")
        return {
            "one_sentence_summary": rec.summary_one_sentence,
            "briefing_bullets": rec.briefing_bullets,
            "generated_by": "cached",
        }

    # ------------------------------------------------------------------
    # Frames & Hybrid Search
    # ------------------------------------------------------------------

    @app.get("/api/sessions/{session_id}/frames")
    def search_session_frames(
        session_id: str,
        q: str | None = Query(default=None),
        zone: str | None = Query(default=None),
        object_type: str | None = Query(default=None),
        start_time: str | None = Query(default=None),
        end_time: str | None = Query(default=None),
        alerts_only: bool = Query(default=False),
        mode: SearchMode = Query(default="hybrid"),
        top_k: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        _require_session(session_id)
        results = active_db.search_frames(
            session_id,
            query=q,
            zone=zone or None,
            object_type=object_type or None,
            start_time=start_time or None,
            end_time=end_time or None,
            alerts_only=alerts_only,
            mode=mode,
            top_k=top_k,
        )
        return {
            "session_id": session_id,
            "query": q,
            "mode": mode,
            "count": len(results),
            "results": [r.model_dump(mode="json") for r in results],
        }

    @app.get("/api/sessions/{session_id}/frames/{frame_id}")
    def get_frame_detail(session_id: str, frame_id: str) -> dict[str, Any]:
        _require_session(session_id)
        frame = active_db.get_frame_by_id(session_id, frame_id)
        if frame is None:
            raise HTTPException(status_code=404, detail=f"Frame '{frame_id}' not found")
        entities = [
            e.model_dump(mode="json")
            for e in active_db.list_entities(session_id)
            if e.entity_id in frame.entity_ids
        ]
        alerts = [
            a.model_dump(mode="json")
            for a in active_db.list_alerts(session_id)
            if a.alert_id in frame.alert_ids or frame_id in a.evidence_frame_ids
        ]
        return {
            "frame": frame.model_dump(mode="json"),
            "entities": entities,
            "alerts": alerts,
        }

    # ------------------------------------------------------------------
    # Entities, Alerts, Telemetry, Analytics
    # ------------------------------------------------------------------

    @app.get("/api/sessions/{session_id}/entities")
    def get_entities(session_id: str) -> dict[str, Any]:
        _require_session(session_id)
        entities = active_db.list_entities(session_id)
        return {
            "session_id": session_id,
            "count": len(entities),
            "entities": [e.model_dump(mode="json") for e in entities],
        }

    @app.get("/api/sessions/{session_id}/alerts")
    def get_alerts(
        session_id: str,
        severity: str | None = Query(default=None),
        zone: str | None = Query(default=None),
    ) -> dict[str, Any]:
        _require_session(session_id)
        alerts = active_db.list_alerts(session_id, severity=severity, zone=zone)
        return {
            "session_id": session_id,
            "count": len(alerts),
            "unacknowledged_count": sum(1 for a in alerts if not a.acknowledged),
            "alerts": [a.model_dump(mode="json") for a in alerts],
        }

    @app.post("/api/alerts/{alert_id}/ack")
    async def ack_alert(alert_id: str, body: AckRequest | None = None) -> dict[str, Any]:
        desired = body.acknowledged if body is not None else None
        updated = active_db.acknowledge_alert(alert_id, acknowledged=desired)
        if updated is None:
            raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found")
        payload = updated.model_dump(mode="json")
        await ws_manager.broadcast_json("alert_updated", payload)
        return {"alert": payload}

    @app.get("/api/sessions/{session_id}/telemetry")
    def get_telemetry(session_id: str) -> dict[str, Any]:
        _require_session(session_id)
        packets = active_db.get_telemetry_for_session(session_id)
        return {
            "session_id": session_id,
            "count": len(packets),
            "telemetry": [p.model_dump(mode="json") for p in packets],
        }

    @app.get("/api/sessions/{session_id}/analytics")
    def get_analytics(session_id: str) -> dict[str, Any]:
        _require_session(session_id)
        frames = active_db.list_frames(session_id)
        alerts = active_db.list_alerts(session_id)

        events_by_hour: dict[str, int] = {}
        objects_by_type: dict[str, int] = {}
        alerts_by_severity: dict[str, int] = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        telemetry_trend: list[dict[str, Any]] = []

        for f in frames:
            hour_key = f.timestamp.strftime("%H:00")
            events_by_hour[hour_key] = events_by_hour.get(hour_key, 0) + 1
            for o in f.objects:
                objects_by_type[o.object_type] = objects_by_type.get(o.object_type, 0) + o.count
            if f.telemetry is not None:
                telemetry_trend.append(
                    {
                        "frame_id": f.frame_id,
                        "time": f.timestamp.strftime("%H:%M"),
                        "altitude_m": f.telemetry.altitude_m,
                        "battery_pct": f.telemetry.battery_pct,
                        "speed_ms": f.telemetry.speed_ms,
                    }
                )

        for a in alerts:
            alerts_by_severity[a.severity] = alerts_by_severity.get(a.severity, 0) + 1

        return {
            "session_id": session_id,
            "events_by_hour": [
                {"hour": h, "count": c} for h, c in sorted(events_by_hour.items())
            ],
            "objects_by_type": [
                {"type": t, "count": c}
                for t, c in sorted(objects_by_type.items(), key=lambda x: x[1], reverse=True)
            ],
            "alerts_by_severity": [
                {"severity": sev, "count": cnt} for sev, cnt in alerts_by_severity.items()
            ],
            "telemetry_trend": telemetry_trend,
        }

    # ------------------------------------------------------------------
    # Conversational Q&A, Live Emergency Injection, Replay, Experiments
    # ------------------------------------------------------------------

    @app.post("/api/sessions/{session_id}/ask")
    def ask_sentinel(session_id: str, body: AskRequest) -> dict[str, Any]:
        _require_session(session_id)
        if not body.question.strip():
            raise HTTPException(status_code=400, detail="Question must not be empty")
        resp = answer_question(
            active_db,
            session_id,
            body.question.strip(),
            llm_client=llm_client,
        )
        return resp.model_dump(mode="json")

    @app.post("/api/sessions/{session_id}/inject")
    async def inject_event(session_id: str, body: InjectRequest) -> dict[str, Any]:
        _require_session(session_id)
        seq = inject_seq.get(session_id, 0) + 1
        inject_seq[session_id] = seq

        existing_frames = active_db.list_frames(session_id)
        last_ts = existing_frames[-1].timestamp if existing_frames else datetime(2026, 12, 27, 0, 10, 0)
        base_ts = max(last_ts + timedelta(minutes=7), datetime(2026, 12, 27, 0, 15, 0))

        inj_frames, inj_telemetry = build_injected_event(
            body.kind,
            session_id=session_id,
            base_ts=base_ts,
            seq_offset=seq,
        )
        active_db.insert_telemetry_batch(session_id, inj_telemetry)
        full_telemetry = active_db.get_telemetry_for_session(session_id)

        emitted_frames: list[dict[str, Any]] = []
        emitted_alerts: list[dict[str, Any]] = []

        for f in inj_frames:
            res = pipeline.process_frame(
                f,
                full_telemetry,
                session_id=session_id,
            )
            f_dump = res.frame.model_dump(mode="json")
            emitted_frames.append(f_dump)
            await ws_manager.broadcast_json(
                "frame_processed",
                {"session_id": session_id, "frame": f_dump, "injected": True},
            )
            if res.frame.telemetry is not None:
                await ws_manager.broadcast_json(
                    "telemetry_tick",
                    {
                        "session_id": session_id,
                        "telemetry": res.frame.telemetry.model_dump(mode="json"),
                        "stale": res.frame.telemetry_stale,
                    },
                )
            for alert, is_new in res.alerts:
                a_dump = alert.model_dump(mode="json")
                emitted_alerts.append(a_dump)
                evt = "alert_created" if is_new else "alert_updated"
                await ws_manager.broadcast_json(evt, a_dump)

        summary = generate_session_summary(
            active_db, session_id, llm_client=llm_client, persist=True
        )
        return {
            "kind": body.kind,
            "frames": emitted_frames,
            "alerts": emitted_alerts,
            "summary": summary.model_dump(mode="json"),
        }

    @app.post("/api/sessions/{session_id}/replay")
    async def control_replay(session_id: str, body: ReplayRequest) -> dict[str, Any]:
        _require_session(session_id)
        try:
            state = await replay.control(session_id, body.action, speed=body.speed)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"replay_state": state}

    @app.get("/api/sessions/{session_id}/experiments")
    def get_experiments(session_id: str) -> dict[str, Any]:
        _require_session(session_id)
        if not EXPERIMENTS_PATH.exists():
            return {"available": False, "results": None}
        return {
            "available": True,
            "results": json.loads(EXPERIMENTS_PATH.read_text(encoding="utf-8")),
        }

    # ------------------------------------------------------------------
    # WebSocket live stream
    # ------------------------------------------------------------------

    @app.websocket("/ws/live")
    async def ws_live(websocket: WebSocket) -> None:
        await ws_manager.connect(websocket)
        try:
            await websocket.send_text(
                json.dumps(
                    {
                        "event": "connected",
                        "data": {"status": "live", "sessions": [s.id for s in active_db.list_sessions()]},
                    }
                )
            )
            while True:
                # Keep socket alive; ignore optional ping text from clients
                await websocket.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)
        except Exception:
            ws_manager.disconnect(websocket)

    return app


app = create_app()
