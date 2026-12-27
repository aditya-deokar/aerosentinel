from __future__ import annotations

from typing import Any, Literal, TypedDict

from app.rules import RuleMatch
from app.schemas import (
    AlertRecord,
    EntityRecord,
    EventRecord,
    FrameInput,
    IndexedFrameRecord,
    StructuredObservation,
    TelemetryPacket,
)


class AnalysisState(TypedDict, total=False):
    """Typed LangGraph state carried across the conditional 3-layer analysis pipeline."""

    session_id: str
    llm_mode: Literal["live", "fallback", "hybrid"]
    frame: FrameInput
    telemetry_stream: list[TelemetryPacket]

    # Node 1: observe (Perception: CV / VLM)
    observation: StructuredObservation
    has_image_input: bool

    # Node 2: fuse (Telemetry + Geofence)
    fusion_ctx: dict[str, Any]

    # Node 3: memory_and_events (Temporal Reasoning: tracking + event lifecycle)
    touched_entities: list[EntityRecord]
    touched_events: list[EventRecord]
    entity_event_map: dict[str, str]

    # Node 4: evaluate_policy (Agentic Reasoning: deterministic rules + conditional route)
    rule_matches: list[RuleMatch]
    decision_route: Literal["persist_only", "escalate_alert"]

    # Node 5a / 5b: enrich_and_alert | persist_only
    enriched_matches: list[dict[str, Any]]
    stored_frame: IndexedFrameRecord
    emitted_alerts: list[tuple[AlertRecord, bool]]

    # Metrics for experiments & tracing
    llm_calls: int
    total_latency_ms: float
    total_tokens: int
