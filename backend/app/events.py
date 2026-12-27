from __future__ import annotations

from datetime import datetime
from typing import Any

from app.db import Database
from app.fusion import compute_dwell_seconds, compute_path_linearity
from app.rules import BAG_TYPES, VEHICLE_TYPES
from app.schemas import (
    EntityRecord,
    EventRecord,
    Severity,
    StructuredObservation,
    normalize_timestamp,
)


def _format_duration(seconds: float) -> str:
    sec = int(max(0, round(seconds)))
    if sec < 60:
        return f"{sec}s"
    mins, rem = divmod(sec, 60)
    if mins < 60:
        return f"{mins}m {rem:02d}s" if rem else f"{mins}m"
    hrs, rem_m = divmod(mins, 60)
    return f"{hrs}h {rem_m:02d}m"


def detect_temporal_pattern(
    *,
    entity: EntityRecord | None,
    event_ts: datetime,
    after_hours: bool,
    existing_events: list[EventRecord],
) -> str | None:
    """Lightweight temporal pattern signal comparing the current sighting to session history."""
    if entity is None:
        return None
    if entity.object_type in VEHICLE_TYPES:
        prior_vehicle_hours = [
            e.started_at.hour
            for e in existing_events
            if e.event_type == "vehicle_visit" and e.entity_id != entity.entity_id
        ]
        if after_hours and prior_vehicle_hours and all(6 <= h <= 20 for h in prior_vehicle_hours):
            return "Unusual arrival hour relative to session daytime vehicle baseline."
        if entity.visit_count >= 2:
            return f"Repeat appearance (Visit #{entity.visit_count} in current session)."
    elif entity.object_type == "person" and len(entity.timestamps) >= 2:
        dwell = compute_dwell_seconds(entity.timestamps)
        lin = compute_path_linearity(entity.positions)
        if dwell >= 180 and lin < 0.45:
            return f"Sustained low-linearity dwell ({_format_duration(dwell)}, lin={lin:.2f})."
        if after_hours:
            return "Overnight presence outside daytime operating window."
    return None


def _event_spec_for_entity(
    ent: EntityRecord,
    *,
    zone: str,
    activity: str,
    after_hours: bool,
    in_restricted: bool,
    frame_id: str,
    ts: datetime,
) -> tuple[str, str, str, Severity | None, bool]:
    """Return (event_key, event_type, title, severity_hint, is_anomalous)."""
    if ent.object_type in VEHICLE_TYPES:
        key = f"{ent.canonical_label}:v{ent.visit_count}"
        if ent.whitelisted:
            return (
                key,
                "delivery_drop",
                f"{ent.display_name} — Authorized delivery",
                None,
                False,
            )
        is_anom = ent.visit_count >= 2 or after_hours or in_restricted
        sev: Severity | None = (
            "CRITICAL"
            if in_restricted
            else ("HIGH" if (ent.visit_count >= 2 and after_hours) else ("MEDIUM" if ent.visit_count >= 2 else None))
        )
        label = (
            f"{ent.display_name} — Visit #{ent.visit_count}"
            + (" (Repeat)" if ent.visit_count >= 2 else "")
        )
        return (key, "vehicle_visit", label, sev, is_anom)

    if ent.object_type in BAG_TYPES:
        dwell = compute_dwell_seconds(ent.timestamps)
        is_anom = dwell >= 120
        return (
            f"{ent.canonical_label}:bag",
            "unattended_object",
            f"Unattended {ent.display_name}",
            "MEDIUM" if is_anom else None,
            is_anom,
        )

    if ent.object_type == "person":
        if ent.whitelisted and not in_restricted:
            return (
                f"{ent.canonical_label}:transit",
                "authorized_transit",
                f"{ent.display_name} — Routine transit",
                None,
                False,
            )
        if activity == "gathering":
            return (
                f"{ent.canonical_label}:crowd",
                "crowd_event",
                f"Crowd gathering at {zone.replace('_', ' ')}",
                "MEDIUM",
                True,
            )
        if in_restricted:
            return (
                f"{ent.canonical_label}:restricted",
                "restricted_intrusion",
                f"Restricted-zone intrusion ({zone.replace('_', ' ')})",
                "CRITICAL",
                True,
            )
        dwell = compute_dwell_seconds(ent.timestamps)
        lin = compute_path_linearity(ent.positions)
        if dwell >= 180 and lin < 0.45:
            return (
                f"{ent.canonical_label}:loiter",
                "loitering_sequence",
                f"Loitering sequence at {zone.replace('_', ' ')}",
                "CRITICAL" if after_hours else "HIGH",
                True,
            )
        if after_hours:
            return (
                f"{ent.canonical_label}:after_hours",
                "after_hours_presence",
                f"After-hours person at {zone.replace('_', ' ')}",
                "CRITICAL" if zone == "main_gate" else "HIGH",
                True,
            )
        return (
            f"{ent.canonical_label}:activity",
            "person_activity",
            f"{ent.display_name} at {zone.replace('_', ' ')}",
            None,
            False,
        )

    return (
        f"{ent.canonical_label}:obs",
        "observation_event",
        f"{ent.display_name} at {zone.replace('_', ' ')}",
        None,
        False,
    )


def aggregate_frame_events(
    *,
    database: Database,
    session_id: str,
    frame_id: str,
    event_ts: datetime | str,
    observation: StructuredObservation,
    fusion_ctx: dict[str, Any],
    touched_entities: list[EntityRecord],
) -> tuple[list[EventRecord], dict[str, str]]:
    """Aggregate a frame into durable Event-level memory rows.

    Returns (updated_events_for_frame, entity_id_to_event_id_map).
    """
    ts = normalize_timestamp(event_ts)
    zone = str(fusion_ctx.get("zone") or observation.zone)
    after_hours = bool(fusion_ctx.get("after_hours"))
    in_restricted = bool(fusion_ctx.get("in_restricted_zone"))
    telemetry = fusion_ctx.get("telemetry")
    stale = bool(fusion_ctx.get("telemetry_stale"))

    existing_events = database.list_events(session_id)
    by_id = {e.event_id: e for e in existing_events}
    updated: list[EventRecord] = []
    entity_event_map: dict[str, str] = {}

    for ent in touched_entities:
        # When a single entity escalates (e.g. after_hours -> restricted or loitering),
        # keep one clean lifecycle event per (entity, visit/stage key)
        key, event_type, title, sev_hint, is_anom = _event_spec_for_entity(
            ent,
            zone=zone,
            activity=observation.activity,
            after_hours=after_hours,
            in_restricted=in_restricted,
            frame_id=frame_id,
            ts=ts,
        )
        # Upgrade existing in-session person event if intruder escalates from after_hours -> loitering
        if ent.object_type == "person" and not ent.whitelisted and event_type in ("loitering_sequence", "restricted_intrusion"):
            prior_id = f"{session_id}:evt:{ent.canonical_label}:after_hours"
            if prior_id in by_id:
                key = f"{ent.canonical_label}:after_hours"

        event_id = f"{session_id}:evt:{key}"
        existing = by_id.get(event_id)
        pattern_note = detect_temporal_pattern(
            entity=ent,
            event_ts=ts,
            after_hours=after_hours,
            existing_events=existing_events,
        )

        if existing is None:
            started_at = ts
            ended_at = ts
            frame_ids = [frame_id]
            zones_visited = [zone]
        else:
            frame_ids = list(existing.frame_ids)
            if frame_id not in frame_ids:
                frame_ids.append(frame_id)
            zones_visited = list(existing.zones_visited)
            if zone not in zones_visited:
                zones_visited.append(zone)
            started_at = min(existing.started_at, ts)
            ended_at = max(existing.ended_at, ts)

        duration_sec = max(0.0, (ended_at - started_at).total_seconds())
        zones_txt = ", ".join(z.replace("_", " ") for z in zones_visited)
        summary = (
            f"{ent.display_name} observed across {len(frame_ids)} frame"
            f"{'s' if len(frame_ids) != 1 else ''} ({zones_txt})"
            + (f" over {_format_duration(duration_sec)}." if duration_sec > 0 else ".")
        )
        track_status = "closed" if observation.activity == "exiting" else "active"
        # Preserve highest anomaly / severity flag across lifecycle
        merged_anom = is_anom or (existing.is_anomalous if existing else False)
        merged_sev = sev_hint or (existing.severity_hint if existing else None)
        merged_type = event_type if (existing is None or is_anom) else existing.event_type
        merged_title = title if (existing is None or is_anom) else existing.title

        record = EventRecord(
            event_id=event_id,
            session_id=session_id,
            event_type=merged_type,
            title=merged_title,
            summary=summary,
            zone=zone,
            zones_visited=zones_visited,
            entity_id=ent.entity_id,
            track_status=track_status,  # type: ignore[arg-type]
            started_at=started_at,
            ended_at=ended_at,
            duration_sec=duration_sec,
            frame_ids=frame_ids,
            severity_hint=merged_sev,
            is_anomalous=merged_anom,
            pattern_note=pattern_note or (existing.pattern_note if existing else None),
            metadata={
                "visit_count": ent.visit_count,
                "activity": observation.activity,
                "whitelisted": ent.whitelisted,
                "is_temporary_id": ent.is_temporary_id,
                "path_linearity": (
                    compute_path_linearity(ent.positions) if len(ent.positions) >= 2 else None
                ),
            },
        )
        saved = database.upsert_event(record)
        by_id[saved.event_id] = saved
        updated.append(saved)
        entity_event_map[ent.entity_id] = saved.event_id

    # Telemetry anomalies (objectless frames) also produce durable Event records
    if stale or (
        telemetry is not None
        and telemetry.flight_status == "in_flight"
        and telemetry.battery_pct < 20.0
    ):
        kind = "stale" if stale else "low_bat"
        ev_id = f"{session_id}:evt:telemetry:{kind}:{frame_id}"
        title = (
            f"Telemetry signal dropout ({zone.replace('_', ' ')})"
            if stale
            else f"Low battery RTH ({telemetry.battery_pct:.0f}% in flight)"
        )
        sev: Severity = ("MEDIUM" if after_hours else "LOW") if stale else "HIGH"
        ev = EventRecord(
            event_id=ev_id,
            session_id=session_id,
            event_type="telemetry_event",
            title=title,
            summary=observation.summary_line,
            zone=zone,
            zones_visited=[zone],
            entity_id=None,
            track_status="closed",
            started_at=ts,
            ended_at=ts,
            duration_sec=0.0,
            frame_ids=[frame_id],
            severity_hint=sev,
            is_anomalous=True,
            pattern_note="Drone health / datalink anomaly affecting surveillance coverage.",
            metadata={"telemetry_stale": stale, "battery_pct": telemetry.battery_pct if telemetry else None},
        )
        saved_tel = database.upsert_event(ev)
        updated.append(saved_tel)

    return updated, entity_event_map
