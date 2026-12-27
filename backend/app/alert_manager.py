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

    def hydrate_from_db(self, session_id: str) -> int:
        """Restore active cooldown keys from persisted alerts after a server restart."""
        alerts = self.db.list_alerts(session_id)
        restored = 0
        # Walk oldest -> newest so the latest event timestamp wins per dedup key
        for alert in sorted(alerts, key=lambda a: a.timestamp):
            entity_key = None
            if alert.decision_trace and isinstance(alert.decision_trace, dict):
                entity_key = (alert.decision_trace.get("temporal") or {}).get("entity_key")
            if not entity_key and alert.entity_id:
                entity_key = alert.entity_id.split(":", 1)[-1]
            if not entity_key:
                if alert.rule_id == "crowd_threshold":
                    entity_key = f"crowd_{alert.zone}"
                elif alert.rule_id == "telemetry_anomaly":
                    entity_key = (
                        "drone_low_battery"
                        if "battery" in alert.title.lower()
                        else "drone_telemetry_stale"
                    )
                else:
                    entity_key = f"restricted_{alert.zone}"
            dedup_zone = "*" if alert.rule_id == "repeat_unknown_vehicle" else alert.zone
            key = (session_id, alert.rule_id, dedup_zone, entity_key)
            self._active_by_key[key] = (alert.alert_id, alert.timestamp)
            restored += 1
        return restored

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
        event_id: str | None = None,
        decision_trace: dict[str, Any] | None = None,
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
                    merged_trace = decision_trace or existing.decision_trace
                    if merged_trace and isinstance(merged_trace, dict):
                        action_blk = dict(merged_trace.get("action") or {})
                        action_blk["dedup_merged"] = len(merged_frames) > 1
                        action_blk["frame_count"] = len(merged_frames)
                        action_blk["escalated"] = bool(escalated)
                        merged_trace = {**merged_trace, "action": action_blk}
                    updated = existing.model_copy(
                        update={
                            "evidence_frame_ids": merged_frames,
                            "severity": new_sev,
                            "title": match.title if len(merged_frames) > 1 else existing.title,
                            "explanation": explanation_override or existing.explanation,
                            "recommended_action": action_override or existing.recommended_action,
                            "event_id": event_id or existing.event_id,
                            "decision_trace": merged_trace,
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
            event_id=event_id,
            telemetry_snapshot=tel_snapshot,
            decision_trace=decision_trace,
            timestamp=ts,
            acknowledged=False,
        )
        saved = self.db.upsert_alert(record)
        self.db.link_alert_to_frame(session_id, frame_id, saved.alert_id)
        self._active_by_key[dedup_key] = (saved.alert_id, ts)
        return saved, True
