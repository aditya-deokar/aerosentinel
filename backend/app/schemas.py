from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

FlightStatus = Literal["standby", "taking_off", "in_flight", "landing", "returning_home"]
DockStatus = Literal["docked", "launched", "charging", "error"]
Severity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
ZoneType = Literal["normal", "entry", "restricted", "dock"]
FrameSource = Literal["sim_text", "video_frame", "injected"]
ExtractionSource = Literal["llm", "fallback", "cv_plus_llm"]
SessionMode = Literal["simulated", "aerial_video"]
SearchMode = Literal["keyword", "vector", "hybrid"]

SEVERITY_RANK: dict[str, int] = {
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}


def normalize_timestamp(value: datetime | str) -> datetime:
    """Normalize timestamps to naive ISO datetimes for consistent comparisons."""
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1]
        dt = datetime.fromisoformat(cleaned)
    else:
        dt = value
    if dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return dt


class TelemetryPacket(BaseModel):
    """Flat telemetry contract aligned with FlytBase protocol attributes."""

    timestamp: datetime
    drone_id: str = "drone-1"
    lat: float
    lon: float
    altitude_m: float = Field(ge=0.0)
    speed_ms: float = Field(ge=0.0)
    heading_deg: float = Field(ge=0.0, lt=360.0)
    battery_pct: float = Field(ge=0.0, le=100.0)
    flight_status: FlightStatus = "in_flight"
    dock_status: DockStatus = "launched"

    @field_validator("timestamp", mode="before")
    @classmethod
    def _norm_ts(cls, v: datetime | str) -> datetime:
        return normalize_timestamp(v)

    @field_validator("heading_deg", mode="before")
    @classmethod
    def _wrap_heading(cls, v: float) -> float:
        return float(v) % 360.0


class DetectedObject(BaseModel):
    """Structured object observation with optional normalized bbox & ground-plane footpoint."""

    object_type: str
    subtype: str | None = None
    color: str | None = None
    make_model: str | None = None
    count: int = Field(default=1, ge=1)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    attribute_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    track_key: str | None = None
    bbox_norm: tuple[float, float, float, float] | None = None
    foot_point_norm: tuple[float, float] | None = None
    whitelisted: bool = False

    @field_validator("object_type")
    @classmethod
    def _clean_type(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("bbox_norm")
    @classmethod
    def _validate_bbox_norm(
        cls, v: tuple[float, float, float, float] | None
    ) -> tuple[float, float, float, float] | None:
        if v is None:
            return None
        x1, y1, x2, y2 = (float(c) for c in v)
        if not (0.0 <= x1 < x2 <= 1.0 and 0.0 <= y1 < y2 <= 1.0):
            raise ValueError(
                f"bbox_norm must satisfy 0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1, got {v}"
            )
        return (x1, y1, x2, y2)

    @field_validator("foot_point_norm")
    @classmethod
    def _validate_norm_point(
        cls, v: tuple[float, float] | None
    ) -> tuple[float, float] | None:
        if v is None:
            return None
        x, y = float(v[0]), float(v[1])
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValueError(f"foot_point_norm values must be within [0, 1], got {v}")
        return (x, y)


class FrameInput(BaseModel):
    """Incoming frame payload from Mode A simulator, Mode B video extract, or live injection."""

    frame_id: str
    session_id: str
    timestamp: datetime
    source: FrameSource = "sim_text"
    description: str
    image_url: str | None = None
    zone_hint: str | None = None
    detected_objects_hint: list[DetectedObject] = Field(default_factory=list)

    @field_validator("timestamp", mode="before")
    @classmethod
    def _norm_ts(cls, v: datetime | str) -> datetime:
        return normalize_timestamp(v)


class StructuredObservation(BaseModel):
    """Normalized scene understanding produced by Observation node (LLM or fallback)."""

    summary_line: str
    objects: list[DetectedObject] = Field(default_factory=list)
    activity: str = "clear"
    zone: str = "perimeter_fence"
    risk_hint: str | None = None
    extraction_source: ExtractionSource = "fallback"


class EntityRecord(BaseModel):
    """Persistent cross-frame tracked entity within a session.

    Note: track_key / entity_id represents a temporary continuity ID, not verified real-world identity.
    """

    entity_id: str
    session_id: str
    canonical_label: str
    display_name: str
    object_type: str
    visit_count: int = Field(default=1, ge=1)
    first_seen: datetime
    last_seen: datetime
    zones_visited: list[str] = Field(default_factory=list)
    frame_ids: list[str] = Field(default_factory=list)
    positions: list[tuple[float, float]] = Field(default_factory=list)
    timestamps: list[datetime] = Field(default_factory=list)
    whitelisted: bool = False
    track_status: Literal["active", "closed"] = "active"
    is_temporary_id: bool = True

    @field_validator("first_seen", "last_seen", mode="before")
    @classmethod
    def _norm_ts(cls, v: datetime | str) -> datetime:
        return normalize_timestamp(v)


class EventRecord(BaseModel):
    """Durable Event-level memory aggregating one or more frame observations."""

    event_id: str
    session_id: str
    event_type: str
    title: str
    summary: str
    zone: str
    zones_visited: list[str] = Field(default_factory=list)
    entity_id: str | None = None
    track_status: Literal["active", "closed"] = "active"
    started_at: datetime
    ended_at: datetime
    duration_sec: float = Field(default=0.0, ge=0.0)
    frame_ids: list[str] = Field(default_factory=list)
    severity_hint: Severity | None = None
    is_anomalous: bool = False
    pattern_note: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("started_at", "ended_at", mode="before")
    @classmethod
    def _norm_ts(cls, v: datetime | str) -> datetime:
        return normalize_timestamp(v)


class AlertRecord(BaseModel):
    """Evidence-backed security or drone telemetry alert."""

    alert_id: str
    session_id: str
    rule_id: str
    alert_type: str
    severity: Severity
    zone: str
    title: str
    explanation: str
    recommended_action: str
    evidence_frame_ids: list[str] = Field(default_factory=list)
    entity_id: str | None = None
    event_id: str | None = None
    telemetry_snapshot: dict[str, Any] | None = None
    decision_trace: dict[str, Any] | None = None
    timestamp: datetime
    acknowledged: bool = False

    @field_validator("timestamp", mode="before")
    @classmethod
    def _norm_ts(cls, v: datetime | str) -> datetime:
        return normalize_timestamp(v)


class IndexedFrameRecord(BaseModel):
    """Stored frame enriched with fused telemetry, observation, entity and alert links."""

    id: str
    session_id: str
    frame_id: str
    timestamp: datetime
    source: FrameSource
    zone: str
    activity: str
    description: str
    summary_line: str
    image_url: str | None = None
    objects: list[DetectedObject] = Field(default_factory=list)
    telemetry: TelemetryPacket | None = None
    telemetry_stale: bool = False
    entity_ids: list[str] = Field(default_factory=list)
    alert_ids: list[str] = Field(default_factory=list)
    searchable_text: str = ""

    @field_validator("timestamp", mode="before")
    @classmethod
    def _norm_ts(cls, v: datetime | str) -> datetime:
        return normalize_timestamp(v)


class SearchResult(BaseModel):
    """Ranked search hit returned by hybrid frame index."""

    frame: IndexedFrameRecord
    score: float
    match_reason: str
    keyword_rank: int | None = None
    vector_rank: int | None = None
    vector_similarity: float | None = None


class SessionSummary(BaseModel):
    """Executive summary produced by the reporting agent."""

    one_sentence_summary: str
    briefing_bullets: list[str] = Field(default_factory=list)
    generated_by: Literal["llm", "fallback"] = "fallback"


class SessionRecord(BaseModel):
    """Metadata container for a simulated or aerial video patrol session."""

    id: str
    name: str
    mode: SessionMode = "simulated"
    started_at: datetime | None = None
    ended_at: datetime | None = None
    summary_one_sentence: str | None = None
    briefing_bullets: list[str] = Field(default_factory=list)
    status: str = "ready"


class QAResponse(BaseModel):
    """Grounded Q&A answer with validated frame citations."""

    answer: str
    cited_frame_ids: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    evidence_preview: list[dict[str, Any]] = Field(default_factory=list)
    generated_by: Literal["llm", "fallback"] = "fallback"
