from __future__ import annotations

import json
import re
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    event,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings
from app.embeddings import cosine_similarity, embed_text
from app.schemas import (
    SEVERITY_RANK,
    AlertRecord,
    DetectedObject,
    EntityRecord,
    EventRecord,
    IndexedFrameRecord,
    SearchMode,
    SearchResult,
    SessionRecord,
    TelemetryPacket,
    normalize_timestamp,
)

RRF_K = 60
_FTS_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")


class Base(DeclarativeBase):
    pass


class SessionORM(Base):
    __tablename__ = "sessions"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    mode = Column(String, nullable=False, default="simulated")
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    summary_one_sentence = Column(Text, nullable=True)
    briefing_json = Column(Text, nullable=False, default="[]")
    status = Column(String, nullable=False, default="ready")


class TelemetryORM(Base):
    __tablename__ = "telemetry_packets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String, nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    drone_id = Column(String, nullable=False, default="drone-1")
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    altitude_m = Column(Float, nullable=False)
    speed_ms = Column(Float, nullable=False)
    heading_deg = Column(Float, nullable=False)
    battery_pct = Column(Float, nullable=False)
    flight_status = Column(String, nullable=False)
    dock_status = Column(String, nullable=False)

    __table_args__ = (
        Index("ix_telemetry_session_ts", "session_id", "timestamp"),
    )


class FrameORM(Base):
    __tablename__ = "frames"

    id = Column(String, primary_key=True)  # "{session_id}:{frame_id}"
    session_id = Column(String, nullable=False, index=True)
    frame_id = Column(String, nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    source = Column(String, nullable=False, default="sim_text")
    zone = Column(String, nullable=False, index=True)
    activity = Column(String, nullable=False, default="clear")
    description = Column(Text, nullable=False)
    summary_line = Column(Text, nullable=False)
    image_url = Column(String, nullable=True)
    objects_json = Column(Text, nullable=False, default="[]")
    object_types_text = Column(String, nullable=False, default="")
    telemetry_json = Column(Text, nullable=True)
    telemetry_stale = Column(Boolean, nullable=False, default=False)
    embedding_json = Column(Text, nullable=False, default="[]")
    embedding_model = Column(String, nullable=False, default="")
    entity_ids_json = Column(Text, nullable=False, default="[]")
    alert_ids_json = Column(Text, nullable=False, default="[]")
    searchable_text = Column(Text, nullable=False, default="")

    __table_args__ = (
        Index("ix_frames_session_ts", "session_id", "timestamp"),
    )


class EntityORM(Base):
    __tablename__ = "entities"

    id = Column(String, primary_key=True)  # "{session_id}:{canonical_label}"
    session_id = Column(String, nullable=False, index=True)
    canonical_label = Column(String, nullable=False, index=True)
    display_name = Column(String, nullable=False)
    object_type = Column(String, nullable=False, index=True)
    visit_count = Column(Integer, nullable=False, default=1)
    first_seen = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False)
    zones_visited_json = Column(Text, nullable=False, default="[]")
    frame_ids_json = Column(Text, nullable=False, default="[]")
    positions_json = Column(Text, nullable=False, default="[]")
    timestamps_json = Column(Text, nullable=False, default="[]")
    whitelisted = Column(Boolean, nullable=False, default=False)


class EventORM(Base):
    __tablename__ = "events"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, index=True)
    event_type = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    summary = Column(Text, nullable=False)
    zone = Column(String, nullable=False, index=True)
    zones_visited_json = Column(Text, nullable=False, default="[]")
    entity_id = Column(String, nullable=True, index=True)
    track_status = Column(String, nullable=False, default="active")
    started_at = Column(DateTime, nullable=False, index=True)
    ended_at = Column(DateTime, nullable=False)
    duration_sec = Column(Float, nullable=False, default=0.0)
    frame_ids_json = Column(Text, nullable=False, default="[]")
    severity_hint = Column(String, nullable=True)
    is_anomalous = Column(Boolean, nullable=False, default=False)
    pattern_note = Column(Text, nullable=True)
    metadata_json = Column(Text, nullable=False, default="{}")

    __table_args__ = (
        Index("ix_events_session_started", "session_id", "started_at"),
    )


class AlertORM(Base):
    __tablename__ = "alerts"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, index=True)
    rule_id = Column(String, nullable=False, index=True)
    alert_type = Column(String, nullable=False)
    severity = Column(String, nullable=False, index=True)
    zone = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    explanation = Column(Text, nullable=False)
    recommended_action = Column(Text, nullable=False)
    evidence_frame_ids_json = Column(Text, nullable=False, default="[]")
    entity_id = Column(String, nullable=True)
    event_id = Column(String, nullable=True, index=True)
    telemetry_snapshot_json = Column(Text, nullable=True)
    decision_trace_json = Column(Text, nullable=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    acknowledged = Column(Boolean, nullable=False, default=False)


def sanitize_fts_query(raw_query: str, *, operator: str = "OR") -> str:
    """Convert arbitrary user text into a safe FTS5 MATCH query."""
    tokens = _FTS_TOKEN_RE.findall(raw_query.lower())
    if not tokens:
        return ""
    # Prefix matching on longer tokens helps e.g. "loiter" match "loitering"
    safe_terms = [f'"{tok}"*' if len(tok) >= 4 else f'"{tok}"' for tok in tokens]
    joiner = " AND " if operator.upper() == "AND" else " OR "
    return joiner.join(dict.fromkeys(safe_terms))


def _row_to_frame(row: FrameORM) -> IndexedFrameRecord:
    raw_objects = json.loads(row.objects_json or "[]")
    raw_tel = json.loads(row.telemetry_json) if row.telemetry_json else None
    return IndexedFrameRecord(
        id=row.id,
        session_id=row.session_id,
        frame_id=row.frame_id,
        timestamp=row.timestamp,
        source=row.source,  # type: ignore[arg-type]
        zone=row.zone,
        activity=row.activity,
        description=row.description,
        summary_line=row.summary_line,
        image_url=row.image_url,
        objects=[DetectedObject(**o) for o in raw_objects],
        telemetry=TelemetryPacket(**raw_tel) if raw_tel else None,
        telemetry_stale=bool(row.telemetry_stale),
        entity_ids=json.loads(row.entity_ids_json or "[]"),
        alert_ids=json.loads(row.alert_ids_json or "[]"),
        searchable_text=row.searchable_text or "",
    )


def _row_to_entity(row: EntityORM) -> EntityRecord:
    positions = [tuple(p) for p in json.loads(row.positions_json or "[]")]
    timestamps = [normalize_timestamp(t) for t in json.loads(row.timestamps_json or "[]")]
    return EntityRecord(
        entity_id=row.id,
        session_id=row.session_id,
        canonical_label=row.canonical_label,
        display_name=row.display_name,
        object_type=row.object_type,
        visit_count=row.visit_count,
        first_seen=row.first_seen,
        last_seen=row.last_seen,
        zones_visited=json.loads(row.zones_visited_json or "[]"),
        frame_ids=json.loads(row.frame_ids_json or "[]"),
        positions=positions,  # type: ignore[arg-type]
        timestamps=timestamps,
        whitelisted=bool(row.whitelisted),
    )


def _row_to_event(row: EventORM) -> EventRecord:
    return EventRecord(
        event_id=row.id,
        session_id=row.session_id,
        event_type=row.event_type,
        title=row.title,
        summary=row.summary,
        zone=row.zone,
        zones_visited=json.loads(row.zones_visited_json or "[]"),
        entity_id=row.entity_id,
        track_status=row.track_status,  # type: ignore[arg-type]
        started_at=row.started_at,
        ended_at=row.ended_at,
        duration_sec=float(row.duration_sec or 0.0),
        frame_ids=json.loads(row.frame_ids_json or "[]"),
        severity_hint=row.severity_hint,  # type: ignore[arg-type]
        is_anomalous=bool(row.is_anomalous),
        pattern_note=row.pattern_note,
        metadata=json.loads(row.metadata_json or "{}"),
    )


def _row_to_alert(row: AlertORM) -> AlertRecord:
    return AlertRecord(
        alert_id=row.id,
        session_id=row.session_id,
        rule_id=row.rule_id,
        alert_type=row.alert_type,
        severity=row.severity,  # type: ignore[arg-type]
        zone=row.zone,
        title=row.title,
        explanation=row.explanation,
        recommended_action=row.recommended_action,
        evidence_frame_ids=json.loads(row.evidence_frame_ids_json or "[]"),
        entity_id=row.entity_id,
        event_id=row.event_id,
        telemetry_snapshot=(
            json.loads(row.telemetry_snapshot_json) if row.telemetry_snapshot_json else None
        ),
        decision_trace=(
            json.loads(row.decision_trace_json) if row.decision_trace_json else None
        ),
        timestamp=row.timestamp,
        acknowledged=bool(row.acknowledged),
    )


def _row_to_session(row: SessionORM) -> SessionRecord:
    return SessionRecord(
        id=row.id,
        name=row.name,
        mode=row.mode,  # type: ignore[arg-type]
        started_at=row.started_at,
        ended_at=row.ended_at,
        summary_one_sentence=row.summary_one_sentence,
        briefing_bullets=json.loads(row.briefing_json or "[]"),
        status=row.status,
    )


class Database:
    """SQLite (WAL + FTS5) repository with Postgres+pgvector-ready search boundary."""

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or settings.database_url
        self.is_sqlite = self.database_url.startswith("sqlite")
        connect_args = {"check_same_thread": False} if self.is_sqlite else {}
        self.engine = create_engine(
            self.database_url,
            connect_args=connect_args,
            future=True,
        )
        if self.is_sqlite:
            @event.listens_for(self.engine, "connect")
            def _set_sqlite_pragma(dbapi_conn: Any, _record: Any) -> None:
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.execute("PRAGMA synchronous=NORMAL;")
                cursor.execute("PRAGMA busy_timeout=5000;")
                cursor.close()

        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def init_db(self) -> None:
        Base.metadata.create_all(bind=self.engine)
        if self.is_sqlite:
            with self.engine.begin() as conn:
                # Lightweight additive migration for pre-existing local SQLite DB files
                existing_cols = {
                    row[1] for row in conn.execute(text("PRAGMA table_info(alerts)")).fetchall()
                }
                if "event_id" not in existing_cols:
                    conn.execute(text("ALTER TABLE alerts ADD COLUMN event_id VARCHAR"))
                if "decision_trace_json" not in existing_cols:
                    conn.execute(text("ALTER TABLE alerts ADD COLUMN decision_trace_json TEXT"))
                conn.execute(
                    text(
                        """
                        CREATE VIRTUAL TABLE IF NOT EXISTS frames_fts USING fts5(
                            frame_pk UNINDEXED,
                            session_id UNINDEXED,
                            zone,
                            searchable_text,
                            tokenize='porter unicode61'
                        );
                        """
                    )
                )

    def close(self) -> None:
        self.engine.dispose()

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------

    def upsert_session(self, record: SessionRecord) -> SessionRecord:
        with self.session_scope() as s:
            row = s.get(SessionORM, record.id)
            if row is None:
                row = SessionORM(id=record.id, name=record.name)
                s.add(row)
            row.name = record.name
            row.mode = record.mode
            row.started_at = record.started_at
            row.ended_at = record.ended_at
            row.summary_one_sentence = record.summary_one_sentence
            row.briefing_json = json.dumps(record.briefing_bullets)
            row.status = record.status
            s.flush()
            return _row_to_session(row)

    def get_session(self, session_id: str) -> SessionRecord | None:
        with self.session_scope() as s:
            row = s.get(SessionORM, session_id)
            return _row_to_session(row) if row else None

    def list_sessions(self) -> list[SessionRecord]:
        with self.session_scope() as s:
            rows = s.query(SessionORM).order_by(SessionORM.id.asc()).all()
            return [_row_to_session(r) for r in rows]

    def update_session_summary(
        self,
        session_id: str,
        one_sentence_summary: str,
        briefing_bullets: list[str],
    ) -> None:
        with self.session_scope() as s:
            row = s.get(SessionORM, session_id)
            if row is None:
                return
            row.summary_one_sentence = one_sentence_summary
            row.briefing_json = json.dumps(briefing_bullets)

    def reset_session(self, session_id: str, *, keep_session_row: bool = False) -> None:
        """Delete all frames, telemetry, entities, alerts, and FTS entries for one session."""
        with self.session_scope() as s:
            s.query(FrameORM).filter(FrameORM.session_id == session_id).delete()
            s.query(TelemetryORM).filter(TelemetryORM.session_id == session_id).delete()
            s.query(EntityORM).filter(EntityORM.session_id == session_id).delete()
            s.query(EventORM).filter(EventORM.session_id == session_id).delete()
            s.query(AlertORM).filter(AlertORM.session_id == session_id).delete()
            if self.is_sqlite:
                s.execute(
                    text("DELETE FROM frames_fts WHERE session_id = :sid"),
                    {"sid": session_id},
                )
            if not keep_session_row:
                s.query(SessionORM).filter(SessionORM.id == session_id).delete()

    # ------------------------------------------------------------------
    # Telemetry
    # ------------------------------------------------------------------

    def insert_telemetry_batch(
        self, session_id: str, packets: list[TelemetryPacket]
    ) -> int:
        if not packets:
            return 0
        with self.session_scope() as s:
            rows = [
                TelemetryORM(
                    session_id=session_id,
                    timestamp=p.timestamp,
                    drone_id=p.drone_id,
                    lat=p.lat,
                    lon=p.lon,
                    altitude_m=p.altitude_m,
                    speed_ms=p.speed_ms,
                    heading_deg=p.heading_deg,
                    battery_pct=p.battery_pct,
                    flight_status=p.flight_status,
                    dock_status=p.dock_status,
                )
                for p in packets
            ]
            s.add_all(rows)
            return len(rows)

    def get_telemetry_for_session(self, session_id: str) -> list[TelemetryPacket]:
        with self.session_scope() as s:
            rows = (
                s.query(TelemetryORM)
                .filter(TelemetryORM.session_id == session_id)
                .order_by(TelemetryORM.timestamp.asc())
                .all()
            )
            return [
                TelemetryPacket(
                    timestamp=r.timestamp,
                    drone_id=r.drone_id,
                    lat=r.lat,
                    lon=r.lon,
                    altitude_m=r.altitude_m,
                    speed_ms=r.speed_ms,
                    heading_deg=r.heading_deg,
                    battery_pct=r.battery_pct,
                    flight_status=r.flight_status,  # type: ignore[arg-type]
                    dock_status=r.dock_status,  # type: ignore[arg-type]
                )
                for r in rows
            ]

    # ------------------------------------------------------------------
    # Frames + FTS5 + Embedding
    # ------------------------------------------------------------------

    def upsert_frame(
        self,
        record: IndexedFrameRecord,
        *,
        embedding: list[float] | None = None,
        embedding_model: str | None = None,
        force_fallback_embedding: bool = False,
    ) -> IndexedFrameRecord:
        pk = record.id or f"{record.session_id}:{record.frame_id}"
        if embedding is None:
            embedding, embedding_model = embed_text(
                record.searchable_text or record.description,
                force_fallback=force_fallback_embedding,
            )
        obj_types = " ".join(
            sorted({o.object_type.lower() for o in record.objects if o.object_type})
        )

        with self.session_scope() as s:
            row = s.get(FrameORM, pk)
            if row is None:
                row = FrameORM(id=pk, session_id=record.session_id, frame_id=record.frame_id)
                s.add(row)
            row.session_id = record.session_id
            row.frame_id = record.frame_id
            row.timestamp = record.timestamp
            row.source = record.source
            row.zone = record.zone
            row.activity = record.activity
            row.description = record.description
            row.summary_line = record.summary_line
            row.image_url = record.image_url
            row.objects_json = json.dumps([o.model_dump() for o in record.objects])
            row.object_types_text = obj_types
            row.telemetry_json = (
                json.dumps(record.telemetry.model_dump(mode="json"))
                if record.telemetry
                else None
            )
            row.telemetry_stale = record.telemetry_stale
            row.embedding_json = json.dumps(embedding)
            row.embedding_model = embedding_model or ""
            row.entity_ids_json = json.dumps(record.entity_ids)
            row.alert_ids_json = json.dumps(record.alert_ids)
            row.searchable_text = record.searchable_text

            if self.is_sqlite:
                s.execute(
                    text("DELETE FROM frames_fts WHERE frame_pk = :pk"),
                    {"pk": pk},
                )
                s.execute(
                    text(
                        """
                        INSERT INTO frames_fts(frame_pk, session_id, zone, searchable_text)
                        VALUES (:pk, :sid, :zone, :txt)
                        """
                    ),
                    {
                        "pk": pk,
                        "sid": record.session_id,
                        "zone": record.zone,
                        "txt": record.searchable_text,
                    },
                )
            s.flush()
            return _row_to_frame(row)

    def link_alert_to_frame(self, session_id: str, frame_id: str, alert_id: str) -> None:
        pk = f"{session_id}:{frame_id}"
        with self.session_scope() as s:
            row = s.get(FrameORM, pk)
            if row is None:
                return
            ids: list[str] = json.loads(row.alert_ids_json or "[]")
            if alert_id not in ids:
                ids.append(alert_id)
                row.alert_ids_json = json.dumps(ids)

    def get_frame_by_id(self, session_id: str, frame_id: str) -> IndexedFrameRecord | None:
        pk = f"{session_id}:{frame_id}"
        with self.session_scope() as s:
            row = s.get(FrameORM, pk)
            return _row_to_frame(row) if row else None

    def list_frames(self, session_id: str) -> list[IndexedFrameRecord]:
        with self.session_scope() as s:
            rows = (
                s.query(FrameORM)
                .filter(FrameORM.session_id == session_id)
                .order_by(FrameORM.timestamp.asc(), FrameORM.frame_id.asc())
                .all()
            )
            return [_row_to_frame(r) for r in rows]

    # ------------------------------------------------------------------
    # Entities (cross-frame memory)
    # ------------------------------------------------------------------

    def upsert_entity(self, record: EntityRecord) -> EntityRecord:
        pk = record.entity_id or f"{record.session_id}:{record.canonical_label}"
        with self.session_scope() as s:
            row = s.get(EntityORM, pk)
            if row is None:
                row = EntityORM(
                    id=pk,
                    session_id=record.session_id,
                    canonical_label=record.canonical_label,
                    display_name=record.display_name,
                    object_type=record.object_type,
                    first_seen=record.first_seen,
                    last_seen=record.last_seen,
                )
                s.add(row)
            row.canonical_label = record.canonical_label
            row.display_name = record.display_name
            row.object_type = record.object_type
            row.visit_count = record.visit_count
            row.first_seen = record.first_seen
            row.last_seen = record.last_seen
            row.zones_visited_json = json.dumps(record.zones_visited)
            row.frame_ids_json = json.dumps(record.frame_ids)
            row.positions_json = json.dumps([list(p) for p in record.positions])
            row.timestamps_json = json.dumps([t.isoformat() for t in record.timestamps])
            row.whitelisted = record.whitelisted
            s.flush()
            return _row_to_entity(row)

    def get_entity_by_label(
        self, session_id: str, canonical_label: str
    ) -> EntityRecord | None:
        with self.session_scope() as s:
            row = (
                s.query(EntityORM)
                .filter(
                    EntityORM.session_id == session_id,
                    EntityORM.canonical_label == canonical_label,
                )
                .first()
            )
            return _row_to_entity(row) if row else None

    def list_entities(self, session_id: str) -> list[EntityRecord]:
        with self.session_scope() as s:
            rows = (
                s.query(EntityORM)
                .filter(EntityORM.session_id == session_id)
                .order_by(EntityORM.first_seen.asc())
                .all()
            )
            return [_row_to_entity(r) for r in rows]

    # ------------------------------------------------------------------
    # Events (Event-level memory lifecycle)
    # ------------------------------------------------------------------

    def upsert_event(self, record: EventRecord) -> EventRecord:
        with self.session_scope() as s:
            row = s.get(EventORM, record.event_id)
            if row is None:
                row = EventORM(
                    id=record.event_id,
                    session_id=record.session_id,
                    event_type=record.event_type,
                    title=record.title,
                    summary=record.summary,
                    zone=record.zone,
                    started_at=record.started_at,
                    ended_at=record.ended_at,
                )
                s.add(row)
            row.event_type = record.event_type
            row.title = record.title
            row.summary = record.summary
            row.zone = record.zone
            row.zones_visited_json = json.dumps(record.zones_visited)
            row.entity_id = record.entity_id
            row.track_status = record.track_status
            row.started_at = record.started_at
            row.ended_at = record.ended_at
            row.duration_sec = record.duration_sec
            row.frame_ids_json = json.dumps(record.frame_ids)
            row.severity_hint = record.severity_hint
            row.is_anomalous = record.is_anomalous
            row.pattern_note = record.pattern_note
            row.metadata_json = json.dumps(record.metadata)
            s.flush()
            return _row_to_event(row)

    def get_event_by_id(self, event_id: str) -> EventRecord | None:
        with self.session_scope() as s:
            row = s.get(EventORM, event_id)
            return _row_to_event(row) if row else None

    def list_events(
        self,
        session_id: str,
        *,
        event_type: str | None = None,
        zone: str | None = None,
        anomalous_only: bool = False,
    ) -> list[EventRecord]:
        with self.session_scope() as s:
            q = s.query(EventORM).filter(EventORM.session_id == session_id)
            if event_type:
                q = q.filter(EventORM.event_type == event_type)
            if zone:
                q = q.filter(EventORM.zone == zone)
            if anomalous_only:
                q = q.filter(EventORM.is_anomalous.is_(True))
            rows = q.order_by(EventORM.started_at.asc(), EventORM.id.asc()).all()
            return [_row_to_event(r) for r in rows]

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------

    def upsert_alert(self, record: AlertRecord) -> AlertRecord:
        with self.session_scope() as s:
            row = s.get(AlertORM, record.alert_id)
            if row is None:
                row = AlertORM(
                    id=record.alert_id,
                    session_id=record.session_id,
                    rule_id=record.rule_id,
                    alert_type=record.alert_type,
                    severity=record.severity,
                    zone=record.zone,
                    title=record.title,
                    explanation=record.explanation,
                    recommended_action=record.recommended_action,
                    timestamp=record.timestamp,
                )
                s.add(row)
            row.severity = record.severity
            row.title = record.title
            row.explanation = record.explanation
            row.recommended_action = record.recommended_action
            row.evidence_frame_ids_json = json.dumps(record.evidence_frame_ids)
            row.entity_id = record.entity_id
            row.event_id = record.event_id
            row.telemetry_snapshot_json = (
                json.dumps(record.telemetry_snapshot) if record.telemetry_snapshot else None
            )
            row.decision_trace_json = (
                json.dumps(record.decision_trace) if record.decision_trace else None
            )
            row.timestamp = record.timestamp
            row.acknowledged = record.acknowledged
            s.flush()
            return _row_to_alert(row)

    def get_alert_by_id(self, alert_id: str) -> AlertRecord | None:
        with self.session_scope() as s:
            row = s.get(AlertORM, alert_id)
            return _row_to_alert(row) if row else None

    def list_alerts(
        self,
        session_id: str,
        *,
        severity: str | None = None,
        zone: str | None = None,
    ) -> list[AlertRecord]:
        with self.session_scope() as s:
            q = s.query(AlertORM).filter(AlertORM.session_id == session_id)
            if severity:
                q = q.filter(AlertORM.severity == severity.upper())
            if zone:
                q = q.filter(AlertORM.zone == zone)
            rows = q.all()
            alerts = [_row_to_alert(r) for r in rows]
            alerts.sort(
                key=lambda a: (SEVERITY_RANK.get(a.severity, 0), a.timestamp),
                reverse=True,
            )
            return alerts

    def acknowledge_alert(
        self, alert_id: str, acknowledged: bool | None = None
    ) -> AlertRecord | None:
        with self.session_scope() as s:
            row = s.get(AlertORM, alert_id)
            if row is None:
                return None
            row.acknowledged = (not row.acknowledged) if acknowledged is None else acknowledged
            s.flush()
            return _row_to_alert(row)

    # ------------------------------------------------------------------
    # Hybrid Frame Search (SQL Filters + FTS5 + Vector Cosine + RRF)
    # ------------------------------------------------------------------

    def search_frames(
        self,
        session_id: str,
        *,
        query: str | None = None,
        zone: str | None = None,
        object_type: str | None = None,
        start_time: datetime | str | None = None,
        end_time: datetime | str | None = None,
        alerts_only: bool = False,
        top_k: int = 10,
        mode: SearchMode = "hybrid",
    ) -> list[SearchResult]:
        with self.session_scope() as s:
            q = s.query(FrameORM).filter(FrameORM.session_id == session_id)
            if zone:
                q = q.filter(FrameORM.zone == zone)
            if object_type:
                token = object_type.strip().lower()
                # Match exact space-delimited object types so "car" never matches "carrying"
                rows_filter = f" {token} "
                q = q.filter(
                    ((" " + FrameORM.object_types_text + " ").ilike(f"%{rows_filter}%"))
                )
            if start_time:
                q = q.filter(FrameORM.timestamp >= normalize_timestamp(start_time))
            if end_time:
                q = q.filter(FrameORM.timestamp <= normalize_timestamp(end_time))
            if alerts_only:
                q = q.filter(FrameORM.alert_ids_json != "[]")

            rows = q.order_by(FrameORM.timestamp.asc(), FrameORM.frame_id.asc()).all()
            if not rows:
                return []

            cleaned_query = (query or "").strip()
            if not cleaned_query:
                return [
                    SearchResult(
                        frame=_row_to_frame(r),
                        score=1.0,
                        match_reason="filter_match",
                    )
                    for r in rows[:top_k]
                ]

            allowed_pks = {r.id for r in rows}
            row_by_pk = {r.id: r for r in rows}

            # 1) Keyword ranking via SQLite FTS5 BM25 (or token-overlap fallback on Postgres)
            kw_ranks: dict[str, int] = {}
            if mode in ("keyword", "hybrid"):
                if self.is_sqlite:
                    fts_and = sanitize_fts_query(cleaned_query, operator="AND")
                    fts_or = sanitize_fts_query(cleaned_query, operator="OR")
                    fts_rows: list[Any] = []
                    # Prefer strict AND matches when present so "blue backpack" doesn't rank blue trucks alone
                    if fts_and:
                        and_rows = s.execute(
                            text(
                                """
                                SELECT frame_pk, bm25(frames_fts) AS rank_score
                                FROM frames_fts
                                WHERE session_id = :sid AND frames_fts MATCH :expr
                                ORDER BY rank_score ASC
                                """
                            ),
                            {"sid": session_id, "expr": fts_and},
                        ).fetchall()
                        fts_rows = [row for row in and_rows if row[0] in allowed_pks]
                    if not fts_rows and fts_or:
                        or_rows = s.execute(
                            text(
                                """
                                SELECT frame_pk, bm25(frames_fts) AS rank_score
                                FROM frames_fts
                                WHERE session_id = :sid AND frames_fts MATCH :expr
                                ORDER BY rank_score ASC
                                """
                            ),
                            {"sid": session_id, "expr": fts_or},
                        ).fetchall()
                        fts_rows = [row for row in or_rows if row[0] in allowed_pks]
                    for rank, (fts_pk, _bm25) in enumerate(fts_rows, start=1):
                        kw_ranks[fts_pk] = rank
                else:
                    q_tokens = list(dict.fromkeys(_FTS_TOKEN_RE.findall(cleaned_query.lower())))
                    if q_tokens:
                        scored_kw: list[tuple[str, int]] = []
                        for r in rows:
                            hay = f"{r.zone} {r.searchable_text}".lower()
                            hay_tokens = set(_FTS_TOKEN_RE.findall(hay))
                            hits = sum(
                                1
                                for tok in q_tokens
                                if tok in hay_tokens
                                or (len(tok) >= 4 and any(ht.startswith(tok) for ht in hay_tokens))
                            )
                            if hits > 0:
                                scored_kw.append((r.id, hits))
                        scored_kw.sort(key=lambda item: item[1], reverse=True)
                        for rank, (pk, _hits) in enumerate(scored_kw, start=1):
                            kw_ranks[pk] = rank

            # 2) Vector ranking via cosine similarity (only embed for models actually stored)
            vec_ranks: dict[str, int] = {}
            vec_sims: dict[str, float] = {}
            if mode in ("vector", "hybrid"):
                parsed_docs: list[tuple[FrameORM, list[float]]] = []
                needs_live = False
                needs_fallback = False
                for r in rows:
                    doc_vec = json.loads(r.embedding_json or "[]")
                    if not doc_vec:
                        continue
                    parsed_docs.append((r, doc_vec))
                    if (r.embedding_model or "").startswith("fallback:") or not r.embedding_model:
                        needs_fallback = True
                    else:
                        needs_live = True

                live_q_vec: list[float] | None = None
                if needs_live:
                    live_q_vec, live_model = embed_text(cleaned_query)
                    if live_model.startswith("fallback:"):
                        fallback_q_vec: list[float] | None = live_q_vec
                    else:
                        fallback_q_vec = None
                else:
                    fallback_q_vec = None

                if needs_fallback and fallback_q_vec is None:
                    fallback_q_vec, _fb_model = embed_text(cleaned_query, force_fallback=True)

                scored_vecs: list[tuple[str, float]] = []
                for r, doc_vec in parsed_docs:
                    if live_q_vec is not None and len(live_q_vec) == len(doc_vec):
                        q_vec = live_q_vec
                    elif fallback_q_vec is not None and len(fallback_q_vec) == len(doc_vec):
                        q_vec = fallback_q_vec
                    else:
                        continue
                    sim = cosine_similarity(q_vec, doc_vec)
                    vec_sims[r.id] = round(sim, 4)
                    if sim > 0.0:
                        scored_vecs.append((r.id, sim))
                scored_vecs.sort(key=lambda item: item[1], reverse=True)
                for idx, (pk, _sim) in enumerate(scored_vecs, start=1):
                    vec_ranks[pk] = idx

            # 3) Fuse ranks according to requested mode
            results: list[SearchResult] = []
            if mode == "keyword":
                for pk, r_num in sorted(kw_ranks.items(), key=lambda x: x[1])[:top_k]:
                    results.append(
                        SearchResult(
                            frame=_row_to_frame(row_by_pk[pk]),
                            score=round(1.0 / (RRF_K + r_num), 6),
                            match_reason="keyword_fts",
                            keyword_rank=r_num,
                        )
                    )
            elif mode == "vector":
                for pk, r_num in sorted(vec_ranks.items(), key=lambda x: x[1])[:top_k]:
                    results.append(
                        SearchResult(
                            frame=_row_to_frame(row_by_pk[pk]),
                            score=vec_sims.get(pk, 0.0),
                            match_reason="vector_cosine",
                            vector_rank=r_num,
                            vector_similarity=vec_sims.get(pk),
                        )
                    )
            else:
                candidate_pks = set(kw_ranks.keys()) | set(vec_ranks.keys())
                fused: list[tuple[str, float]] = []
                for pk in candidate_pks:
                    score = 0.0
                    if pk in kw_ranks:
                        score += 1.0 / (RRF_K + kw_ranks[pk])
                    if pk in vec_ranks:
                        score += 1.0 / (RRF_K + vec_ranks[pk])
                    fused.append((pk, score))
                fused.sort(
                    key=lambda item: (item[1], vec_sims.get(item[0], 0.0)),
                    reverse=True,
                )
                for pk, score in fused[:top_k]:
                    k_r = kw_ranks.get(pk)
                    v_r = vec_ranks.get(pk)
                    if k_r and v_r:
                        reason = "hybrid_fts+vector"
                    elif k_r:
                        reason = "keyword_fts"
                    else:
                        reason = "vector_cosine"
                    results.append(
                        SearchResult(
                            frame=_row_to_frame(row_by_pk[pk]),
                            score=round(score, 6),
                            match_reason=reason,
                            keyword_rank=k_r,
                            vector_rank=v_r,
                            vector_similarity=vec_sims.get(pk),
                        )
                    )
            return results


db = Database()
