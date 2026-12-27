from __future__ import annotations

import json
from typing import Any, Literal

from app.agent.llm import LLMClient
from app.config import settings
from app.db import Database
from app.schemas import SessionSummary

SUMMARY_PROMPT = """You are AeroSentinel's Reporting Agent for a docked property-security drone.
Using ONLY the compact session digest below, return STRICT JSON:
{{
  "one_sentence_summary": "Strictly ONE concise executive sentence (<= 35 words) summarizing the whole session.",
  "briefing_bullets": [
    "Activity: ...",
    "Threats: ...",
    "Drone Health: ..."
  ]
}}

Rules:
- Never fabricate events, times, counts, or objects not in the digest.
- Mention returning vehicles (visit_count >= 2) and critical/high alerts clearly.
- If there are zero alerts, state the property remained clear and normal.

Compact Session Digest:
{digest_json}
"""


def build_session_digest(database: Database, session_id: str) -> dict[str, Any]:
    """Build a compact structured session digest (used by summarizer & Phase 09 Exp 3)."""
    session = database.get_session(session_id)
    frames = database.list_frames(session_id)
    entities = database.list_entities(session_id)
    events = database.list_events(session_id)
    alerts = database.list_alerts(session_id)

    alert_counts: dict[str, int] = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for a in alerts:
        alert_counts[a.severity] = alert_counts.get(a.severity, 0) + 1

    object_counts: dict[str, int] = {}
    batteries: list[float] = []
    altitudes: list[float] = []
    stale_frames: list[str] = []

    for f in frames:
        if f.telemetry is not None:
            batteries.append(f.telemetry.battery_pct)
            altitudes.append(f.telemetry.altitude_m)
        if f.telemetry_stale:
            stale_frames.append(f.frame_id)
        for obj in f.objects:
            object_counts[obj.object_type] = object_counts.get(obj.object_type, 0) + obj.count

    top_entities = [
        {
            "name": e.display_name,
            "type": e.object_type,
            "visits": e.visit_count,
            "frames": len(e.frame_ids),
            "zones": e.zones_visited,
            "first_seen": e.first_seen.strftime("%H:%M"),
            "last_seen": e.last_seen.strftime("%H:%M"),
        }
        for e in sorted(entities, key=lambda x: (x.visit_count, len(x.frame_ids)), reverse=True)[:6]
    ]

    key_alerts = [
        {
            "severity": a.severity,
            "rule": a.rule_id,
            "zone": a.zone,
            "title": a.title,
            "time": a.timestamp.strftime("%H:%M"),
            "evidence": a.evidence_frame_ids,
        }
        for a in alerts[:12]
    ]

    return {
        "session_id": session_id,
        "session_name": session.name if session else session_id,
        "mode": session.mode if session else "simulated",
        "frame_count": len(frames),
        "start_time": frames[0].timestamp.isoformat() if frames else None,
        "end_time": frames[-1].timestamp.isoformat() if frames else None,
        "object_sightings": object_counts,
        "top_entities": top_entities,
        "alert_counts": alert_counts,
        "total_alerts": len(alerts),
        "event_count": len(events),
        "anomalous_event_count": sum(1 for ev in events if ev.is_anomalous),
        "key_alerts": key_alerts,
        "drone_health": {
            "min_battery_pct": round(min(batteries), 1) if batteries else None,
            "max_altitude_m": round(max(altitudes), 1) if altitudes else None,
            "min_altitude_m": round(min(altitudes), 1) if altitudes else None,
            "stale_telemetry_frames": stale_frames,
        },
    }


def _fallback_summary(digest: dict[str, Any]) -> SessionSummary:
    frame_count = digest["frame_count"]
    counts = digest["alert_counts"]
    total_alerts = digest["total_alerts"]
    crit = counts.get("CRITICAL", 0)
    high = counts.get("HIGH", 0)
    top_entities = digest["top_entities"]
    health = digest["drone_health"]

    repeat_vehicles = [
        e for e in top_entities if e["visits"] >= 2 and e["type"] in ("truck", "car", "van", "suv", "vehicle")
    ]
    min_bat = health.get("min_battery_pct")
    stale_frames = health.get("stale_telemetry_frames", [])

    # Strictly ONE crisp sentence
    if total_alerts == 0:
        obj_types = list(digest["object_sightings"].keys())
        if obj_types:
            one_sentence = (
                f"Across {frame_count} aerial patrol frames, normal activity "
                f"({', '.join(obj_types)}) was logged with zero security alerts and intact perimeter status."
            )
        else:
            one_sentence = (
                f"Across {frame_count} patrol frames, the property remained completely clear with zero security alerts."
            )
    else:
        parts: list[str] = []
        if repeat_vehicles:
            rv = repeat_vehicles[0]
            parts.append(f"a {rv['name']} entered {rv['visits']} times")
        if crit > 0:
            crit_zones = sorted(
                {a["zone"].replace("_", " ") for a in digest["key_alerts"] if a["severity"] == "CRITICAL"}
            )
            parts.append(
                f"{crit} critical after-hours/restricted alerts fired at {' and '.join(crit_zones)}"
            )
        if min_bat is not None and min_bat < settings.low_battery_threshold_pct:
            parts.append(f"battery dropped to {min_bat:.0f}% triggering RTH")
        if not parts:
            parts.append(f"{total_alerts} security alerts were logged")
        one_sentence = f"Across {frame_count} patrol frames, " + ", while ".join(parts[:2]) + (
            f" ({parts[2]})." if len(parts) > 2 else "."
        )

    # 3 crisp operational bullets
    if top_entities:
        ent_desc = "; ".join(
            f"{e['name']} ({e['visits']} visit{'s' if e['visits'] != 1 else ''}, {e['frames']} frames)"
            for e in top_entities[:3]
        )
    else:
        ent_desc = "No recurring objects detected."

    if total_alerts == 0:
        threat_desc = "Zero alerts raised across all monitored zones."
    else:
        threat_desc = (
            f"{total_alerts} deduplicated alerts "
            f"({crit} CRITICAL, {high} HIGH, {counts.get('MEDIUM', 0)} MEDIUM, {counts.get('LOW', 0)} LOW)."
        )

    if min_bat is not None:
        health_desc = (
            f"Min battery {min_bat:.0f}%, altitude range "
            f"{health.get('min_altitude_m', 0):.0f}–{health.get('max_altitude_m', 0):.0f} m"
            + (
                f"; {len(stale_frames)} stale telemetry frame ({', '.join(stale_frames)})."
                if stale_frames
                else "; telemetry link stable."
            )
        )
    else:
        health_desc = "No telemetry packets recorded."

    return SessionSummary(
        one_sentence_summary=one_sentence,
        briefing_bullets=[
            f"Activity: {ent_desc}",
            f"Threats: {threat_desc}",
            f"Drone Health: {health_desc}",
        ],
        generated_by="fallback",
    )


def generate_session_summary(
    database: Database,
    session_id: str,
    *,
    llm_client: LLMClient | None = None,
    mode_override: Literal["live", "fallback", "hybrid"] | None = None,
    persist: bool = True,
) -> SessionSummary:
    """Generate and optionally persist a 1-sentence executive summary + 3-bullet briefing."""
    digest = build_session_digest(database, session_id)
    client = llm_client or LLMClient()

    prompt = SUMMARY_PROMPT.format(digest_json=json.dumps(digest, separators=(",", ":")))
    parsed = client.generate_json_safe(prompt, mode_override=mode_override)

    if parsed and parsed.get("one_sentence_summary"):
        one = str(parsed["one_sentence_summary"]).strip()
        raw_bullets = parsed.get("briefing_bullets")
        bullets = (
            [str(b).strip() for b in raw_bullets if str(b).strip()][:3]
            if isinstance(raw_bullets, list)
            else []
        )
        if len(bullets) < 3:
            bullets = _fallback_summary(digest).briefing_bullets
        summary = SessionSummary(
            one_sentence_summary=one,
            briefing_bullets=bullets,
            generated_by="llm",
        )
    else:
        summary = _fallback_summary(digest)

    if persist:
        database.update_session_summary(
            session_id,
            summary.one_sentence_summary,
            summary.briefing_bullets,
        )
    return summary
