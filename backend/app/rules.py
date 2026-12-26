from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.config import Settings, settings as default_settings
from app.fusion import compute_dwell_seconds, compute_path_linearity
from app.schemas import (
    SEVERITY_RANK,
    EntityRecord,
    Severity,
    StructuredObservation,
    TelemetryPacket,
    normalize_timestamp,
)

VEHICLE_TYPES = {"truck", "car", "van", "suv", "vehicle"}
BAG_TYPES = {"bag", "backpack", "package", "parcel", "suitcase"}


@dataclass
class RuleMatch:
    """Pure deterministic rule output (zero LLM/DB side effects)."""

    rule_id: str
    alert_type: str
    severity: Severity
    zone: str
    title: str
    reason: str
    entity_key: str
    recommended_action_default: str
    evidence_frame_ids: list[str]
    entity_id: str | None = None


def _entity_in_current_frame(entity: EntityRecord, frame_id: str) -> bool:
    return frame_id in entity.frame_ids


def rule_restricted_zone_breach(
    observation: StructuredObservation,
    fusion_ctx: dict[str, Any],
    entity_snapshots: list[EntityRecord],
    frame_id: str,
) -> list[RuleMatch]:
    if not fusion_ctx.get("in_restricted_zone"):
        return []
    zone = fusion_ctx.get("zone", "warehouse_restricted")
    threat_entities = [
        e
        for e in entity_snapshots
        if _entity_in_current_frame(e, frame_id)
        and not e.whitelisted
        and (e.object_type == "person" or e.object_type in VEHICLE_TYPES)
    ]
    ent = threat_entities[0] if threat_entities else None
    ent_key = ent.canonical_label if ent else f"restricted_{zone}"
    label = ent.display_name if ent else "Unauthorized target"
    return [
        RuleMatch(
            rule_id="restricted_zone_breach",
            alert_type="Restricted Zone Breach",
            severity="CRITICAL",
            zone=zone,
            title=f"{label} inside restricted zone ({zone.replace('_', ' ')})",
            reason=f"{label} ground-plane footpoint entered restricted zone '{zone}'.",
            entity_key=ent_key,
            recommended_action_default=(
                "Dispatch on-site security immediately, lock down zone access, "
                "and keep the drone locked on the target."
            ),
            evidence_frame_ids=[frame_id],
            entity_id=ent.entity_id if ent else None,
        )
    ]


def rule_after_hours_person(
    observation: StructuredObservation,
    fusion_ctx: dict[str, Any],
    entity_snapshots: list[EntityRecord],
    frame_id: str,
) -> list[RuleMatch]:
    if not fusion_ctx.get("after_hours"):
        return []
    zone = fusion_ctx.get("zone", "perimeter_fence")
    unauth_people = [
        o for o in observation.objects if o.object_type == "person" and not o.whitelisted
    ]
    if not unauth_people:
        return []

    zone_obj = fusion_ctx.get("zone_obj") or {}
    is_high_risk_zone = zone == "main_gate" or bool(zone_obj.get("restricted"))
    severity: Severity = "CRITICAL" if is_high_risk_zone else "HIGH"

    person_entities = [
        e
        for e in entity_snapshots
        if _entity_in_current_frame(e, frame_id)
        and e.object_type == "person"
        and not e.whitelisted
    ]
    ent = person_entities[0] if person_entities else None
    ent_key = ent.canonical_label if ent else f"person_{zone}"
    count = sum(o.count for o in unauth_people)
    noun = "Person" if count == 1 else f"{count} people"

    return [
        RuleMatch(
            rule_id="after_hours_person",
            alert_type="After-Hours Intrusion",
            severity=severity,
            zone=zone,
            title=f"{noun} detected after hours at {zone.replace('_', ' ')}",
            reason=f"{noun} observed inside overnight curfew window at '{zone}'.",
            entity_key=ent_key,
            recommended_action_default=(
                "Activate perimeter floodlights, verify identity via optical zoom, "
                "and notify the on-call security guard."
            ),
            evidence_frame_ids=[frame_id],
            entity_id=ent.entity_id if ent else None,
        )
    ]


def rule_loitering(
    observation: StructuredObservation,
    fusion_ctx: dict[str, Any],
    entity_snapshots: list[EntityRecord],
    frame_id: str,
    cfg: Settings,
) -> list[RuleMatch]:
    matches: list[RuleMatch] = []
    zone = fusion_ctx.get("zone", "perimeter_fence")
    after_hours = bool(fusion_ctx.get("after_hours"))

    for ent in entity_snapshots:
        if ent.object_type != "person" or ent.whitelisted:
            continue
        if not _entity_in_current_frame(ent, frame_id):
            continue
        if len(ent.timestamps) < 2:
            continue
        dwell = compute_dwell_seconds(ent.timestamps)
        linearity = compute_path_linearity(ent.positions)
        if dwell >= cfg.loiter_dwell_seconds and linearity < cfg.loiter_linearity_threshold:
            severity: Severity = "CRITICAL" if after_hours else "HIGH"
            mins = dwell / 60.0
            matches.append(
                RuleMatch(
                    rule_id="loitering",
                    alert_type="Loitering Detected",
                    severity=severity,
                    zone=zone,
                    title=f"Person loitering at {zone.replace('_', ' ')} ({mins:.1f} min)",
                    reason=(
                        f"Tracked entity '{ent.display_name}' dwelled {dwell:.0f}s in '{zone}' "
                        f"with pacing/stationary path linearity {linearity:.2f} "
                        f"(threshold < {cfg.loiter_linearity_threshold:.2f})."
                    ),
                    entity_key=ent.canonical_label,
                    recommended_action_default=(
                        "Flag feed for live operator review, keep drone tracking target trajectory, "
                        "and prepare guard dispatch if target approaches entry points."
                    ),
                    evidence_frame_ids=[frame_id],
                    entity_id=ent.entity_id,
                )
            )
    return matches


def rule_repeat_unknown_vehicle(
    observation: StructuredObservation,
    fusion_ctx: dict[str, Any],
    entity_snapshots: list[EntityRecord],
    frame_id: str,
) -> list[RuleMatch]:
    matches: list[RuleMatch] = []
    zone = fusion_ctx.get("zone", "main_gate")
    after_hours = bool(fusion_ctx.get("after_hours"))

    for ent in entity_snapshots:
        if ent.object_type not in VEHICLE_TYPES or ent.whitelisted:
            continue
        if not _entity_in_current_frame(ent, frame_id):
            continue
        if ent.visit_count >= 2:
            severity: Severity = "HIGH" if after_hours else "MEDIUM"
            matches.append(
                RuleMatch(
                    rule_id="repeat_unknown_vehicle",
                    alert_type="Repeat Unknown Vehicle",
                    severity=severity,
                    zone=zone,
                    title=f"{ent.display_name} returned (Visit #{ent.visit_count})",
                    reason=(
                        f"Non-whitelisted vehicle '{ent.display_name}' has entered the property "
                        f"{ent.visit_count} times in this session (first seen "
                        f"{ent.first_seen.strftime('%H:%M')})."
                    ),
                    entity_key=ent.canonical_label,
                    recommended_action_default=(
                        "Verify license plate against visitor/vendor schedule and cross-check "
                        "earlier entry frames."
                    ),
                    evidence_frame_ids=[frame_id],
                    entity_id=ent.entity_id,
                )
            )
    return matches


def rule_abandoned_object(
    observation: StructuredObservation,
    fusion_ctx: dict[str, Any],
    entity_snapshots: list[EntityRecord],
    frame_id: str,
    cfg: Settings,
) -> list[RuleMatch]:
    matches: list[RuleMatch] = []
    zone = fusion_ctx.get("zone", "garage")
    person_present = any(o.object_type == "person" for o in observation.objects)
    if person_present:
        return []

    for ent in entity_snapshots:
        if ent.object_type not in BAG_TYPES or ent.whitelisted:
            continue
        if not _entity_in_current_frame(ent, frame_id):
            continue
        dwell = compute_dwell_seconds(ent.timestamps)
        if dwell >= cfg.abandoned_object_seconds:
            matches.append(
                RuleMatch(
                    rule_id="abandoned_object",
                    alert_type="Unattended Object",
                    severity="MEDIUM",
                    zone=zone,
                    title=f"Unattended {ent.display_name} at {zone.replace('_', ' ')}",
                    reason=(
                        f"'{ent.display_name}' remained unattended in '{zone}' for "
                        f"{dwell:.0f}s with no nearby person."
                    ),
                    entity_key=ent.canonical_label,
                    recommended_action_default=(
                        "Dispatch a guard for cautious visual inspection and review earlier "
                        "entry frames to identify who left the item."
                    ),
                    evidence_frame_ids=[frame_id],
                    entity_id=ent.entity_id,
                )
            )
    return matches


def rule_crowd_threshold(
    observation: StructuredObservation,
    fusion_ctx: dict[str, Any],
    frame_id: str,
    cfg: Settings,
) -> list[RuleMatch]:
    zone = fusion_ctx.get("zone", "perimeter_fence")
    total_people = sum(o.count for o in observation.objects if o.object_type == "person")
    if total_people < cfg.crowd_threshold:
        return []
    return [
        RuleMatch(
            rule_id="crowd_threshold",
            alert_type="Crowd Gathering",
            severity="MEDIUM",
            zone=zone,
            title=f"Crowd of {total_people} people near {zone.replace('_', ' ')}",
            reason=(
                f"{total_people} people detected in a single frame at '{zone}' "
                f"(threshold >= {cfg.crowd_threshold})."
            ),
            entity_key=f"crowd_{zone}",
            recommended_action_default=(
                "Monitor group movement and confirm whether a scheduled event or maintenance "
                "crew is authorized in this zone."
            ),
            evidence_frame_ids=[frame_id],
            entity_id=None,
        )
    ]


def rule_telemetry_anomaly(
    fusion_ctx: dict[str, Any],
    frame_id: str,
    cfg: Settings,
) -> list[RuleMatch]:
    matches: list[RuleMatch] = []
    zone = fusion_ctx.get("zone", "dock_pad")
    telemetry: TelemetryPacket | None = fusion_ctx.get("telemetry")
    stale = bool(fusion_ctx.get("telemetry_stale"))
    after_hours = bool(fusion_ctx.get("after_hours"))

    if stale:
        matches.append(
            RuleMatch(
                rule_id="telemetry_anomaly",
                alert_type="Telemetry Signal Dropout",
                severity="MEDIUM" if after_hours else "LOW",
                zone=zone,
                title=f"Stale drone telemetry over {zone.replace('_', ' ')}",
                reason=(
                    f"No fresh telemetry packet received within "
                    f"{cfg.telemetry_stale_window_seconds:.1f}s window; using last-known values."
                ),
                entity_key="drone_telemetry_stale",
                recommended_action_default=(
                    "Check dock RF link health and monitor frame stream continuity."
                ),
                evidence_frame_ids=[frame_id],
                entity_id=None,
            )
        )

    if (
        telemetry is not None
        and telemetry.flight_status == "in_flight"
        and telemetry.battery_pct < cfg.low_battery_threshold_pct
    ):
        matches.append(
            RuleMatch(
                rule_id="telemetry_anomaly",
                alert_type="Low Drone Battery",
                severity="HIGH",
                zone=zone,
                title=f"Low drone battery in flight ({telemetry.battery_pct:.0f}%)",
                reason=(
                    f"Battery dropped to {telemetry.battery_pct:.1f}% while status is "
                    f"'{telemetry.flight_status}' (threshold < {cfg.low_battery_threshold_pct:.0f}%)."
                ),
                entity_key="drone_low_battery",
                recommended_action_default=(
                    "Initiate immediate Return-to-Home (RTH) to the charging dock and verify "
                    "safe landing telemetry."
                ),
                evidence_frame_ids=[frame_id],
                entity_id=None,
            )
        )

    return matches


class RuleEngine:
    """Evaluates all 7 deterministic security and telemetry rules."""

    def __init__(self, cfg: Settings | None = None) -> None:
        self.cfg = cfg or default_settings

    def evaluate(
        self,
        observation: StructuredObservation,
        fusion_ctx: dict[str, Any],
        entity_snapshots: list[EntityRecord],
        frame_id: str,
        timestamp: datetime | str | None = None,
    ) -> list[RuleMatch]:
        _ = normalize_timestamp(timestamp) if timestamp is not None else None
        matches: list[RuleMatch] = []
        matches.extend(
            rule_restricted_zone_breach(observation, fusion_ctx, entity_snapshots, frame_id)
        )
        matches.extend(
            rule_after_hours_person(observation, fusion_ctx, entity_snapshots, frame_id)
        )
        matches.extend(
            rule_loitering(observation, fusion_ctx, entity_snapshots, frame_id, self.cfg)
        )
        matches.extend(
            rule_repeat_unknown_vehicle(observation, fusion_ctx, entity_snapshots, frame_id)
        )
        matches.extend(
            rule_abandoned_object(observation, fusion_ctx, entity_snapshots, frame_id, self.cfg)
        )
        matches.extend(rule_crowd_threshold(observation, fusion_ctx, frame_id, self.cfg))
        matches.extend(rule_telemetry_anomaly(fusion_ctx, frame_id, self.cfg))

        matches.sort(key=lambda m: SEVERITY_RANK.get(m.severity, 0), reverse=True)
        return matches
