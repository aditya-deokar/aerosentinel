from __future__ import annotations

from typing import Any, Literal, TypedDict

from app.rules import RuleMatch
from app.schemas import (
    AlertRecord,
    EntityRecord,
    FrameInput,
    IndexedFrameRecord,
    StructuredObservation,
    TelemetryPacket,
)


class AnalysisState(TypedDict, total=False):
    """Typed LangGraph state carried across the 5-node frame analysis pipeline.

    Inspired by evISR_Intelligence/agents/swarm_state.py.
    """

    session_id: str
    llm_mode: Literal["live", "fallback", "hybrid"]
    frame: FrameInput
    telemetry_stream: list[TelemetryPacket]

    # Node 1: observe
    observation: StructuredObservation

    # Node 2: fuse
    fusion_ctx: dict[str, Any]

    # Node 3: memory
    touched_entities: list[EntityRecord]

    # Node 4: security_analyst
    rule_matches: list[RuleMatch]
    enriched_matches: list[dict[str, Any]]

    # Node 5: persist_and_alert
    stored_frame: IndexedFrameRecord
    emitted_alerts: list[tuple[AlertRecord, bool]]

    # Metrics for Phase 09 experiments & tracing
    llm_calls: int
    total_latency_ms: float
    total_tokens: int
