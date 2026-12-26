from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from langgraph.graph import END, StateGraph

from app.agent.llm import LLMClient
from app.agent.state import AnalysisState
from app.alert_manager import AlertManager
from app.config import Settings, settings as default_settings
from app.db import Database, db as default_db
from app.embeddings import build_searchable_text
from app.entities import update_session_entities
from app.fusion import bind_telemetry, build_fusion_context
from app.rules import RuleEngine
from app.schemas import (
    AlertRecord,
    EntityRecord,
    FrameInput,
    IndexedFrameRecord,
    SessionMode,
    SessionRecord,
    TelemetryPacket,
)
from app.simulator import load_zones


@dataclass
class PipelineFrameResult:
    frame: IndexedFrameRecord
    entities: list[EntityRecord] = field(default_factory=list)
    alerts: list[tuple[AlertRecord, bool]] = field(default_factory=list)
    llm_calls: int = 0
    total_latency_ms: float = 0.0
    total_tokens: int = 0


class AeroSentinelPipeline:
    """5-node LangGraph StateGraph for drone frame understanding, memory, and alerting.

    Graph topology (adapted from evISR_Intelligence/agents/swarm_graph.py):
        observe -> fuse -> memory -> security_analyst -> persist_and_alert -> END
    """

    def __init__(
        self,
        *,
        database: Database | None = None,
        alert_manager: AlertManager | None = None,
        zones: list[dict[str, Any]] | None = None,
        cfg: Settings | None = None,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.cfg = cfg or default_settings
        self.db = database or default_db
        self.alert_manager = alert_manager or AlertManager(database=self.db, cfg=self.cfg)
        self.zones = zones if zones is not None else load_zones()
        self.rule_engine = RuleEngine(cfg=self.cfg)
        self.llm = llm_client or LLMClient(cfg=self.cfg)
        self.graph = self._compile_graph()

    def _compile_graph(self):
        workflow = StateGraph(AnalysisState)
        workflow.add_node("observe", self._observe_node)
        workflow.add_node("fuse", self._fuse_node)
        workflow.add_node("memory", self._memory_node)
        workflow.add_node("security_analyst", self._security_analyst_node)
        workflow.add_node("persist_and_alert", self._persist_and_alert_node)

        workflow.set_entry_point("observe")
        workflow.add_edge("observe", "fuse")
        workflow.add_edge("fuse", "memory")
        workflow.add_edge("memory", "security_analyst")
        workflow.add_edge("security_analyst", "persist_and_alert")
        workflow.add_edge("persist_and_alert", END)
        return workflow.compile()

    def _observe_node(self, state: AnalysisState) -> dict[str, Any]:
        frame = state["frame"]
        telemetry, stale = bind_telemetry(
            frame.timestamp,
            state.get("telemetry_stream", []),
            window_sec=self.cfg.telemetry_stale_window_seconds,
        )
        obs, meta = self.llm.extract_observation(
            frame,
            telemetry=telemetry,
            telemetry_stale=stale,
            mode_override=state.get("llm_mode"),
        )
        return {
            "observation": obs,
            "llm_calls": state.get("llm_calls", 0) + (1 if meta["used_llm"] else 0),
            "total_latency_ms": state.get("total_latency_ms", 0.0) + meta["latency_ms"],
            "total_tokens": state.get("total_tokens", 0) + meta["tokens"],
        }

    def _fuse_node(self, state: AnalysisState) -> dict[str, Any]:
        obs = state["observation"]
        fusion_ctx = build_fusion_context(
            state["frame"],
            state.get("telemetry_stream", []),
            self.zones,
            cfg=self.cfg,
            objects=obs.objects,
        )
        return {"fusion_ctx": fusion_ctx}

    def _memory_node(self, state: AnalysisState) -> dict[str, Any]:
        frame = state["frame"]
        obs = state["observation"]
        fusion_ctx = state["fusion_ctx"]
        touched = update_session_entities(
            database=self.db,
            session_id=state["session_id"],
            frame_id=frame.frame_id,
            event_ts=frame.timestamp,
            zone=fusion_ctx["zone"],
            objects=obs.objects,
            activity=obs.activity,
        )
        return {"touched_entities": touched}

    def _security_analyst_node(self, state: AnalysisState) -> dict[str, Any]:
        frame = state["frame"]
        obs = state["observation"]
        fusion_ctx = state["fusion_ctx"]
        touched = state.get("touched_entities", [])

        # Deterministic rule evaluation (zero LLM hallucinations)
        matches = self.rule_engine.evaluate(
            observation=obs,
            fusion_ctx=fusion_ctx,
            entity_snapshots=touched,
            frame_id=frame.frame_id,
            timestamp=frame.timestamp,
        )
        entity_by_id = {e.entity_id: e for e in touched}

        llm_calls = state.get("llm_calls", 0)
        latency_ms = state.get("total_latency_ms", 0.0)
        tokens = state.get("total_tokens", 0)
        enriched: list[dict[str, Any]] = []

        # Only call LLM enrichment when a deterministic rule actually fired!
        for match in matches:
            ent = entity_by_id.get(match.entity_id) if match.entity_id else None
            expl, action, meta = self.llm.enrich_alert(
                match=match,
                frame=frame,
                entity=ent,
                telemetry=fusion_ctx.get("telemetry"),
                telemetry_stale=bool(fusion_ctx.get("telemetry_stale")),
                after_hours=bool(fusion_ctx.get("after_hours")),
                mode_override=state.get("llm_mode"),
            )
            llm_calls += 1 if meta["used_llm"] else 0
            latency_ms += meta["latency_ms"]
            tokens += meta["tokens"]
            enriched.append(
                {
                    "match": match,
                    "explanation": expl,
                    "recommended_action": action,
                }
            )

        return {
            "rule_matches": matches,
            "enriched_matches": enriched,
            "llm_calls": llm_calls,
            "total_latency_ms": latency_ms,
            "total_tokens": tokens,
        }

    def _persist_and_alert_node(self, state: AnalysisState) -> dict[str, Any]:
        frame = state["frame"]
        obs = state["observation"]
        fusion_ctx = state["fusion_ctx"]
        touched = state.get("touched_entities", [])
        telemetry: TelemetryPacket | None = fusion_ctx.get("telemetry")
        stale = bool(fusion_ctx.get("telemetry_stale"))
        session_id = state["session_id"]

        searchable = build_searchable_text(
            frame_id=frame.frame_id,
            zone=fusion_ctx["zone"],
            activity=obs.activity,
            description=frame.description,
            summary_line=obs.summary_line,
            objects=obs.objects,
            timestamp_str=frame.timestamp.strftime("%Y-%m-%d %H:%M"),
            telemetry_stale=stale,
            battery_pct=telemetry.battery_pct if telemetry else None,
            low_battery_threshold_pct=self.cfg.low_battery_threshold_pct,
        )

        record = IndexedFrameRecord(
            id=f"{session_id}:{frame.frame_id}",
            session_id=session_id,
            frame_id=frame.frame_id,
            timestamp=frame.timestamp,
            source=frame.source,
            zone=fusion_ctx["zone"],
            activity=obs.activity,
            description=frame.description,
            summary_line=obs.summary_line,
            image_url=frame.image_url,
            objects=obs.objects,
            telemetry=telemetry,
            telemetry_stale=stale,
            entity_ids=[e.entity_id for e in touched],
            alert_ids=[],
            searchable_text=searchable,
        )
        force_fb = state.get("llm_mode") == "fallback" or not self.cfg.gemini_configured
        saved_frame = self.db.upsert_frame(record, force_fallback_embedding=force_fb)

        emitted: list[tuple[AlertRecord, bool]] = []
        for item in state.get("enriched_matches", []):
            alert, is_new = self.alert_manager.process_match(
                session_id=session_id,
                match=item["match"],
                frame_id=frame.frame_id,
                event_ts=frame.timestamp,
                telemetry=telemetry,
                telemetry_stale=stale,
                explanation_override=item["explanation"],
                action_override=item["recommended_action"],
            )
            emitted.append((alert, is_new))

        if emitted:
            saved_frame = self.db.get_frame_by_id(session_id, frame.frame_id) or saved_frame

        return {
            "stored_frame": saved_frame,
            "emitted_alerts": emitted,
        }

    def process_frame(
        self,
        frame: FrameInput,
        telemetry_stream: list[TelemetryPacket],
        *,
        session_id: str | None = None,
        llm_mode: Literal["live", "fallback", "hybrid"] | None = None,
    ) -> PipelineFrameResult:
        sid = session_id or frame.session_id
        effective_mode = llm_mode or self.cfg.llm_mode
        initial_state: AnalysisState = {
            "session_id": sid,
            "llm_mode": effective_mode,
            "frame": frame,
            "telemetry_stream": telemetry_stream,
            "llm_calls": 0,
            "total_latency_ms": 0.0,
            "total_tokens": 0,
        }
        final_state = self.graph.invoke(initial_state)
        return PipelineFrameResult(
            frame=final_state["stored_frame"],
            entities=final_state.get("touched_entities", []),
            alerts=final_state.get("emitted_alerts", []),
            llm_calls=final_state.get("llm_calls", 0),
            total_latency_ms=final_state.get("total_latency_ms", 0.0),
            total_tokens=final_state.get("total_tokens", 0),
        )

    def process_session(
        self,
        *,
        session_id: str,
        session_name: str,
        mode: SessionMode,
        frames: list[FrameInput],
        telemetry_stream: list[TelemetryPacket],
        llm_mode: Literal["live", "fallback", "hybrid"] | None = None,
        reset: bool = True,
    ) -> list[PipelineFrameResult]:
        if reset:
            self.db.reset_session(session_id)
            self.alert_manager.reset(session_id)

        self.db.upsert_session(
            SessionRecord(
                id=session_id,
                name=session_name,
                mode=mode,
                started_at=frames[0].timestamp if frames else None,
                ended_at=frames[-1].timestamp if frames else None,
                status="running",
            )
        )
        self.db.insert_telemetry_batch(session_id, telemetry_stream)

        results: list[PipelineFrameResult] = []
        for frame in frames:
            results.append(
                self.process_frame(
                    frame,
                    telemetry_stream,
                    session_id=session_id,
                    llm_mode=llm_mode,
                )
            )

        self.db.upsert_session(
            SessionRecord(
                id=session_id,
                name=session_name,
                mode=mode,
                started_at=frames[0].timestamp if frames else None,
                ended_at=frames[-1].timestamp if frames else None,
                status="ready",
            )
        )
        return results
