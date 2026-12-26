from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from app.config import Settings, settings as default_settings
from app.db import Database, db as default_db
from app.rules import RuleMatch
from app.schemas import SEVERITY_RANK, AlertRecord, TelemetryPacket, normalize_timestamp


class ConnectionManager:
    """Active WebSocket broadcaster (adapted from SentinelCV/backend/alert_manager.py)."""

    def __init__(self) -> None:
        self.active_connections: list[Any] = []

    async def connect(self, websocket: Any) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: Any) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast_json(self, event_type: str, payload: dict[str, Any]) -> None:
        message = json.dumps({"event": event_type, "data": payload}, default=str)
        dead: list[Any] = []
        for ws in list(self.active_connections):
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


ws_manager = ConnectionManager()


class AlertManager:
    """Event-time cooldown deduplication that merges evidence_frame_ids[].

    Key engineering choice: cooldown uses frame.timestamp (event time), NOT time.time(),
    so fast replay of a 24-hour patrol never collapses separate daytime and midnight alerts.
    """

    def __init__(
        self,
        database: Database | None = None,
        cfg: Settings | None = None,
    ) -> None:
        self.db = database or default_db
        self.cfg = cfg or default_settings
        # (session_id, rule_id, zone, entity_key) -> (alert_id, last_event_ts)
        self._active_by_key: dict[tuple[str, str, str, str], tuple[str, datetime]] = {}

    def reset(self, session_id: str | None = None) -> None:
        if session_id is None:
            self._active_by_key.clear()
        else:
            for key in [k for k in self._active_by_key if k[0] == session_id]:
                del self._active_by_key[key]

    def process_match(
        self,
        *,
        session_id: str,
        match: RuleMatch,
        frame_id: str,
        event_ts: datetime | str,
        telemetry: TelemetryPacket | None = None,
        telemetry_stale: bool = False,
        explanation_override: str | None = None,
        action_override: str | None = None,
    ) -> tuple[AlertRecord, bool]:
        """Persist or merge a RuleMatch into an evidence-backed AlertRecord.

        Returns (alert_record, is_new).
        """
        ts = normalize_timestamp(event_ts)
        # Deduplicate returning-vehicle alerts across zones on the same visit;
        # keep zone-scoped dedup for location-bound alerts (gate vs warehouse).
        dedup_zone = "*" if match.rule_id == "repeat_unknown_vehicle" else match.zone
        dedup_key = (session_id, match.rule_id, dedup_zone, match.entity_key)
        cooldown = float(self.cfg.alert_cooldown_seconds)

        existing_ref = self._active_by_key.get(dedup_key)
        if existing_ref is not None:
            alert_id, last_ts = existing_ref
            delta_sec = abs((ts - last_ts).total_seconds())
            if delta_sec <= cooldown:
                existing = self.db.get_alert_by_id(alert_id)
                if existing is not None:
                    merged_frames = list(existing.evidence_frame_ids)
                    if frame_id not in merged_frames:
                        merged_frames.append(frame_id)
                    # Escalate severity if the newer frame is more severe
                    escalated = SEVERITY_RANK.get(match.severity, 0) > SEVERITY_RANK.get(
                        existing.severity, 0
                    )
                    new_sev = match.severity if escalated else existing.severity
                    updated = existing.model_copy(
                        update={
                            "evidence_frame_ids": merged_frames,
                            "severity": new_sev,
                            "title": match.title if len(merged_frames) > 1 else existing.title,
                            "explanation": explanation_override or existing.explanation,
                            "recommended_action": action_override or existing.recommended_action,
                            "timestamp": max(existing.timestamp, ts),
                            # Reopen alert for operator review when severity escalates
                            "acknowledged": False if escalated else existing.acknowledged,
                        }
                    )
                    saved = self.db.upsert_alert(updated)
                    self.db.link_alert_to_frame(session_id, frame_id, saved.alert_id)
                    self._active_by_key[dedup_key] = (saved.alert_id, max(last_ts, ts))
                    return saved, False

        tel_snapshot: dict[str, Any] | None = None
        if telemetry is not None:
            tel_snapshot = telemetry.model_dump(mode="json")
            tel_snapshot["telemetry_stale"] = telemetry_stale
        elif telemetry_stale:
            tel_snapshot = {"telemetry_stale": True}

        alert_id = f"ALT-{uuid.uuid4().hex[:8].upper()}"
        record = AlertRecord(
            alert_id=alert_id,
            session_id=session_id,
            rule_id=match.rule_id,
            alert_type=match.alert_type,
            severity=match.severity,
            zone=match.zone,
            title=match.title,
            explanation=explanation_override or match.reason,
            recommended_action=action_override or match.recommended_action_default,
            evidence_frame_ids=list(dict.fromkeys([*match.evidence_frame_ids, frame_id])),
            entity_id=match.entity_id,
            telemetry_snapshot=tel_snapshot,
            timestamp=ts,
            acknowledged=False,
        )
        saved = self.db.upsert_alert(record)
        self.db.link_alert_to_frame(session_id, frame_id, saved.alert_id)
        self._active_by_key[dedup_key] = (saved.alert_id, ts)
        return saved, True
