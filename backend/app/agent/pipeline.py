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
from app.events import aggregate_frame_events
from app.fusion import bind_telemetry, build_fusion_context, compute_dwell_seconds, compute_path_linearity
from app.rules import RuleEngine
from app.schemas import (
    AlertRecord,
    EntityRecord,
    EventRecord,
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
    events: list[EventRecord] = field(default_factory=list)
    alerts: list[tuple[AlertRecord, bool]] = field(default_factory=list)
    decision_route: Literal["persist_only", "escalate_alert"] = "persist_only"
    llm_calls: int = 0
    total_latency_ms: float = 0.0
    total_tokens: int = 0


class AeroSentinelPipeline:
    """Conditional 3-layer LangGraph StateGraph for drone frame intelligence.

    Graph topology:
        observe -> fuse -> memory_and_events -> evaluate_policy
            |-- (matches > 0) -> enrich_and_alert -> END
            |-- (matches == 0) -> persist_only -> END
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
        workflow.add_node("memory_and_events", self._memory_and_events_node)
        workflow.add_node("evaluate_policy", self._evaluate_policy_node)
        workflow.add_node("enrich_and_alert", self._enrich_and_alert_node)
        workflow.add_node("persist_only", self._persist_only_node)

        workflow.set_entry_point("observe")
        workflow.add_edge("observe", "fuse")
        workflow.add_edge("fuse", "memory_and_events")
        workflow.add_edge("memory_and_events", "evaluate_policy")
        workflow.add_conditional_edges(
            "evaluate_policy",
            self._route_decision,
            {
                "escalate_alert": "enrich_and_alert",
                "persist_only": "persist_only",
            },
        )
        workflow.add_edge("enrich_and_alert", END)
        workflow.add_edge("persist_only", END)
        return workflow.compile()

    @staticmethod
    def _route_decision(state: AnalysisState) -> Literal["escalate_alert", "persist_only"]:
        return state.get("decision_route", "persist_only")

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
            "has_image_input": bool(meta.get("has_image_input")),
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

    def _memory_and_events_node(self, state: AnalysisState) -> dict[str, Any]:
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
        events, entity_event_map = aggregate_frame_events(
            database=self.db,
            session_id=state["session_id"],
            frame_id=frame.frame_id,
            event_ts=frame.timestamp,
            observation=obs,
            fusion_ctx=fusion_ctx,
            touched_entities=touched,
        )
        return {
            "touched_entities": touched,
            "touched_events": events,
            "entity_event_map": entity_event_map,
        }

    def _evaluate_policy_node(self, state: AnalysisState) -> dict[str, Any]:
        frame = state["frame"]
        obs = state["observation"]
        fusion_ctx = state["fusion_ctx"]
        touched = state.get("touched_entities", [])

        matches = self.rule_engine.evaluate(
            observation=obs,
            fusion_ctx=fusion_ctx,
            entity_snapshots=touched,
            frame_id=frame.frame_id,
            timestamp=frame.timestamp,
        )
        route: Literal["escalate_alert", "persist_only"] = (
            "escalate_alert" if matches else "persist_only"
        )
        return {"rule_matches": matches, "decision_route": route}

    def _persist_frame_record(self, state: AnalysisState) -> IndexedFrameRecord:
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
        return self.db.upsert_frame(record, force_fallback_embedding=force_fb)

    def _persist_only_node(self, state: AnalysisState) -> dict[str, Any]:
        saved_frame = self._persist_frame_record(state)
        return {"stored_frame": saved_frame, "emitted_alerts": []}

    def _enrich_and_alert_node(self, state: AnalysisState) -> dict[str, Any]:
        saved_frame = self._persist_frame_record(state)
        frame = state["frame"]
        obs = state["observation"]
        fusion_ctx = state["fusion_ctx"]
        touched = state.get("touched_entities", [])
        events = state.get("touched_events", [])
        entity_event_map = state.get("entity_event_map", {})
        telemetry: TelemetryPacket | None = fusion_ctx.get("telemetry")
        stale = bool(fusion_ctx.get("telemetry_stale"))
        after_hours = bool(fusion_ctx.get("after_hours"))
        in_restricted = bool(fusion_ctx.get("in_restricted_zone"))
        session_id = state["session_id"]

        entity_by_id = {e.entity_id: e for e in touched}
        event_by_id = {ev.event_id: ev for ev in events}
        tel_event = next((ev for ev in events if ev.event_type == "telemetry_event"), None)

        llm_calls = state.get("llm_calls", 0)
        latency_ms = state.get("total_latency_ms", 0.0)
        tokens = state.get("total_tokens", 0)
        emitted: list[tuple[AlertRecord, bool]] = []
        enriched_matches: list[dict[str, Any]] = []

        for match in state.get("rule_matches", []):
            ent = entity_by_id.get(match.entity_id) if match.entity_id else None
            expl, action, meta = self.llm.enrich_alert(
                match=match,
                frame=frame,
                entity=ent,
                telemetry=telemetry,
                telemetry_stale=stale,
                after_hours=after_hours,
                mode_override=state.get("llm_mode"),
            )
            llm_calls += 1 if meta["used_llm"] else 0
            latency_ms += meta["latency_ms"]
            tokens += meta["tokens"]

            linked_event_id = (
                entity_event_map.get(match.entity_id)
                if match.entity_id
                else (tel_event.event_id if match.rule_id == "telemetry_anomaly" and tel_event else None)
            )
            linked_event = event_by_id.get(linked_event_id) if linked_event_id else None
            dwell_sec = round(compute_dwell_seconds(ent.timestamps), 1) if ent else 0.0
            linearity = (
                compute_path_linearity(ent.positions)
                if (ent and len(ent.positions) >= 2)
                else None
            )

            decision_trace = {
                "perception": {
                    "source": obs.extraction_source,
                    "frame_id": frame.frame_id,
                    "object_count": sum(o.count for o in obs.objects),
                    "has_image_input": bool(state.get("has_image_input")),
                    "summary_line": obs.summary_line,
                },
                "temporal": {
                    "entity_id": ent.entity_id if ent else None,
                    "entity_key": match.entity_key,
                    "visit_count": ent.visit_count if ent else None,
                    "dwell_sec": dwell_sec,
                    "path_linearity": linearity,
                    "event_id": linked_event_id,
                    "pattern_note": linked_event.pattern_note if linked_event else None,
                },
                "policy": {
                    "rule_id": match.rule_id,
                    "severity": match.severity,
                    "after_hours": after_hours,
                    "in_restricted_zone": in_restricted,
                    "thresholds": self._relevant_thresholds(match.rule_id),
                },
                "action": {
                    "route": "escalate_alert",
                    "llm_enriched": bool(meta["used_llm"]),
                    "dedup_merged": False,
                    "frame_count": 1,
                    "escalated": False,
                },
            }

            alert, is_new = self.alert_manager.process_match(
                session_id=session_id,
                match=match,
                frame_id=frame.frame_id,
                event_ts=frame.timestamp,
                telemetry=telemetry,
                telemetry_stale=stale,
                explanation_override=expl,
                action_override=action,
                event_id=linked_event_id,
                decision_trace=decision_trace,
            )
            emitted.append((alert, is_new))
            enriched_matches.append(
                {"match": match, "explanation": expl, "recommended_action": action}
            )

        if emitted:
            saved_frame = self.db.get_frame_by_id(session_id, frame.frame_id) or saved_frame

        return {
            "stored_frame": saved_frame,
            "emitted_alerts": emitted,
            "enriched_matches": enriched_matches,
            "llm_calls": llm_calls,
            "total_latency_ms": latency_ms,
            "total_tokens": tokens,
        }

    def _relevant_thresholds(self, rule_id: str) -> dict[str, Any]:
        if rule_id == "loitering":
            return {
                "dwell_sec": self.cfg.loiter_dwell_seconds,
                "linearity_max": self.cfg.loiter_linearity_threshold,
            }
        if rule_id == "abandoned_object":
            return {"dwell_sec": self.cfg.abandoned_object_seconds}
        if rule_id == "crowd_threshold":
            return {"people_min": self.cfg.crowd_threshold}
        if rule_id == "after_hours_person":
            return {"curfew": f"{self.cfg.after_hours_start:02d}:00-{self.cfg.after_hours_end:02d}:00"}
        if rule_id == "telemetry_anomaly":
            return {
                "stale_window_sec": self.cfg.telemetry_stale_window_seconds,
                "low_battery_pct": self.cfg.low_battery_threshold_pct,
            }
        if rule_id == "repeat_unknown_vehicle":
            return {"visit_threshold": 2, "new_visit_gap_sec": 1800}
        return {"restricted_polygon": True}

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
            events=final_state.get("touched_events", []),
            alerts=final_state.get("emitted_alerts", []),
            decision_route=final_state.get("decision_route", "persist_only"),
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
