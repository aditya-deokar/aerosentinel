from __future__ import annotations

import re
from datetime import datetime

from app.db import Database
from app.rules import BAG_TYPES, VEHICLE_TYPES
from app.schemas import DetectedObject, EntityRecord, normalize_timestamp

VEHICLE_NEW_VISIT_GAP_SEC = 30 * 60  # 30 minutes absence -> counts as a new visit
PERSON_REUSE_WINDOW_SEC = 10 * 60    # 10 minutes same zone -> continuous track
BAG_REUSE_WINDOW_SEC = 20 * 60       # 20 minutes same zone -> same unattended item

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_MODEL_HYPHEN_RE = re.compile(r"(?<=[a-z])-(?=\d)")


def _slug(value: str) -> str:
    # Normalize "Ford F-150" and "Ford F150" to the same canonical key
    normalized = _MODEL_HYPHEN_RE.sub("", value.strip().lower())
    return _SLUG_RE.sub("_", normalized).strip("_")


def _build_display_name(obj: DetectedObject) -> str:
    if obj.color and obj.make_model:
        return f"{obj.color.title()} {obj.make_model}"
    if obj.make_model:
        return obj.make_model
    if obj.color:
        return f"{obj.color.title()} {obj.object_type.replace('_', ' ').title()}"
    if obj.track_key and "gardener" in obj.track_key.lower():
        return "Gardener"
    if obj.track_key and "courier" in obj.track_key.lower():
        return "Delivery Courier"
    if obj.object_type == "person":
        return "Unknown Person" if not obj.whitelisted else "Authorized Person"
    return obj.object_type.replace("_", " ").title()


def canonicalize_object(
    obj: DetectedObject,
    zone: str,
    ts: datetime,
    active_entities: list[EntityRecord],
) -> tuple[str, EntityRecord | None]:
    """Resolve an observed object to (canonical_label, existing_entity_or_None)."""
    obj_type = obj.object_type.lower()

    # 1. Vehicles with color + make/model resolve across the whole session & zones
    if obj_type in VEHICLE_TYPES:
        if obj.color and obj.make_model:
            label = f"{_slug(obj.color)}_{_slug(obj.make_model)}"
        elif obj.make_model:
            label = f"{_slug(obj.make_model)}_{obj_type}"
        elif obj.track_key:
            label = f"{obj_type}_{_slug(obj.track_key)}"
        elif obj.color:
            label = f"{_slug(obj.color)}_{obj_type}"
        else:
            label = f"unknown_{obj_type}_{_slug(zone)}"

        match = next(
            (e for e in active_entities if e.canonical_label == label),
            None,
        )
        return label, match

    # 2. Explicit track_key (from ByteTrack or scenario continuity)
    if obj.track_key:
        label = f"{obj_type}_{_slug(obj.track_key)}"
        match = next(
            (e for e in active_entities if e.canonical_label == label),
            None,
        )
        return label, match

    # 3. People without track_key: reuse same-zone entity seen within 10 minutes
    if obj_type == "person":
        recent = [
            e
            for e in active_entities
            if e.object_type == "person"
            and zone in e.zones_visited
            and 0.0 <= (ts - e.last_seen).total_seconds() <= PERSON_REUSE_WINDOW_SEC
        ]
        if recent:
            best = max(recent, key=lambda e: e.last_seen)
            return best.canonical_label, best
        return f"person_{_slug(zone)}_{ts.strftime('%H%M')}", None

    # 4. Bags / unattended items: reuse same-zone same-type/color within 20 minutes
    if obj_type in BAG_TYPES:
        color_prefix = f"{_slug(obj.color)}_" if obj.color else ""
        recent = [
            e
            for e in active_entities
            if e.object_type == obj_type
            and zone in e.zones_visited
            and (not color_prefix or e.canonical_label.startswith(color_prefix))
            and 0.0 <= (ts - e.last_seen).total_seconds() <= BAG_REUSE_WINDOW_SEC
        ]
        if recent:
            best = max(recent, key=lambda e: e.last_seen)
            return best.canonical_label, best
        return f"{color_prefix}{obj_type}_{_slug(zone)}_{ts.strftime('%H%M')}", None

    label = f"{obj_type}_{_slug(zone)}"
    match = next((e for e in active_entities if e.canonical_label == label), None)
    return label, match


def update_session_entities(
    *,
    database: Database,
    session_id: str,
    frame_id: str,
    event_ts: datetime | str,
    zone: str,
    objects: list[DetectedObject],
    activity: str = "clear",
) -> list[EntityRecord]:
    """Resolve and persist cross-frame entities for one processed frame.

    Visit-counting rule (avoids falsely counting a parked vehicle's departure as Visit #2):
    a vehicle increments visit_count only when it re-appears after > 30 min absence AND
    the current observation is NOT an exit/parked continuation of the previous stay.
    """
    ts = normalize_timestamp(event_ts)
    active = database.list_entities(session_id)
    touched: list[EntityRecord] = []
    touched_ids: set[str] = set()
    is_continuation_activity = activity in ("exiting", "parked")

    for obj in objects:
        label, existing = canonicalize_object(obj, zone, ts, active)
        entity_id = f"{session_id}:{label}"

        if existing is None:
            record = EntityRecord(
                entity_id=entity_id,
                session_id=session_id,
                canonical_label=label,
                display_name=_build_display_name(obj),
                object_type=obj.object_type.lower(),
                visit_count=1,
                first_seen=ts,
                last_seen=ts,
                zones_visited=[zone],
                frame_ids=[frame_id],
                positions=[obj.foot_point_norm] if obj.foot_point_norm is not None else [],
                timestamps=[ts],
                whitelisted=obj.whitelisted,
            )
            saved = database.upsert_entity(record)
            active.append(saved)
        else:
            already_seen_frame = frame_id in existing.frame_ids
            visit_count = existing.visit_count
            if (
                not already_seen_frame
                and existing.object_type in VEHICLE_TYPES
                and not is_continuation_activity
                and (ts - existing.last_seen).total_seconds() > VEHICLE_NEW_VISIT_GAP_SEC
            ):
                visit_count += 1

            zones_visited = list(existing.zones_visited)
            if zone not in zones_visited:
                zones_visited.append(zone)

            frame_ids = list(existing.frame_ids)
            positions = list(existing.positions)
            timestamps = list(existing.timestamps)
            if not already_seen_frame:
                frame_ids.append(frame_id)
                timestamps.append(ts)
                if obj.foot_point_norm is not None:
                    positions.append(obj.foot_point_norm)
                # Keep chronological order if an out-of-order frame arrives
                if len(timestamps) >= 2 and ts < existing.last_seen:
                    if len(positions) == len(timestamps):
                        ordered = sorted(
                            zip(timestamps, frame_ids, positions), key=lambda item: item[0]
                        )
                        timestamps = [t for t, _f, _p in ordered]
                        frame_ids = [f for _t, f, _p in ordered]
                        positions = [p for _t, _f, p in ordered]
                    else:
                        ordered_tf = sorted(zip(timestamps, frame_ids), key=lambda item: item[0])
                        timestamps = [t for t, _f in ordered_tf]
                        frame_ids = [f for _t, f in ordered_tf]

            updated = existing.model_copy(
                update={
                    "visit_count": visit_count,
                    "first_seen": min(existing.first_seen, ts),
                    "last_seen": max(existing.last_seen, ts),
                    "zones_visited": zones_visited,
                    "frame_ids": frame_ids,
                    "positions": positions,
                    "timestamps": timestamps,
                    "whitelisted": existing.whitelisted or obj.whitelisted,
                }
            )
            saved = database.upsert_entity(updated)
            active = [saved if e.entity_id == saved.entity_id else e for e in active]

        if saved.entity_id not in touched_ids:
            touched.append(saved)
            touched_ids.add(saved.entity_id)

    return touched
