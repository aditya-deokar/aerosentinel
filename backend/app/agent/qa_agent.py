from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any, Literal

from app.agent.llm import LLMClient
from app.config import settings
from app.db import Database
from app.schemas import QAResponse
from app.simulator import load_zones

_FRAME_ID_RE = re.compile(r"\b(?:F\d+|AV\d+|INJ\d+[A-Z]?)\b")
_TIME_RANGE_RE = re.compile(
    r"between\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s+and\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?",
    re.IGNORECASE,
)

QA_SYSTEM_PROMPT = """You are AeroSentinel, a grounded Drone Security Analyst Q&A agent.
Answer the user's question using ONLY the retrieved tool evidence below.

Strict rules:
- Cite supporting frames inline as [Frame F07] or [Frame AV01] using ONLY frame IDs present in the evidence.
- If the retrieved evidence does not support the answer, clearly state that no recorded evidence was found.
- Never fabricate counts, times, vehicles, people, or alerts.
- Keep answers concise, direct, and easy for a property owner to scan.

User Question: {question}
Tools Called: {tools_used}
Retrieved Evidence:
{evidence_json}

Return strict JSON: {{"answer": str}}
"""


# ---------------------------------------------------------------------------
# 4 Read-Only Retrieval Tools
# ---------------------------------------------------------------------------

def tool_search_frames(
    database: Database,
    session_id: str,
    *,
    query: str | None = None,
    zone: str | None = None,
    object_type: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    top_k: int = 8,
) -> list[dict[str, Any]]:
    hits = database.search_frames(
        session_id,
        query=query,
        zone=zone,
        object_type=object_type,
        start_time=start_time,
        end_time=end_time,
        top_k=top_k,
        mode="hybrid",
    )
    return [
        {
            "frame_id": h.frame.frame_id,
            "timestamp": h.frame.timestamp.strftime("%Y-%m-%d %H:%M"),
            "zone": h.frame.zone,
            "activity": h.frame.activity,
            "summary": h.frame.summary_line,
            "description": h.frame.description,
            "objects": [
                f"{o.count}x {(' '.join(p for p in (o.color, o.make_model, o.object_type) if p))}"
                for o in h.frame.objects
            ],
            "battery_pct": h.frame.telemetry.battery_pct if h.frame.telemetry else None,
            "telemetry_stale": h.frame.telemetry_stale,
            "alert_count": len(h.frame.alert_ids),
            "score": h.score,
        }
        for h in hits
    ]


def tool_get_entity_history(
    database: Database, session_id: str, label_or_type: str
) -> list[dict[str, Any]]:
    q = label_or_type.strip().lower()
    entities = database.list_entities(session_id)
    matched = [
        e
        for e in entities
        if q in e.canonical_label.lower()
        or q in e.display_name.lower()
        or q == e.object_type.lower()
        or any(tok in e.canonical_label.lower() for tok in q.split() if len(tok) >= 3)
    ]
    return [
        {
            "entity_id": e.entity_id,
            "name": e.display_name,
            "object_type": e.object_type,
            "visit_count": e.visit_count,
            "first_seen": e.first_seen.strftime("%Y-%m-%d %H:%M"),
            "last_seen": e.last_seen.strftime("%Y-%m-%d %H:%M"),
            "zones_visited": e.zones_visited,
            "frame_ids": e.frame_ids,
        }
        for e in matched
    ]


def tool_list_alerts(
    database: Database,
    session_id: str,
    *,
    severity: str | None = None,
    zone: str | None = None,
) -> list[dict[str, Any]]:
    alerts = database.list_alerts(session_id, severity=severity, zone=zone)
    return [
        {
            "alert_id": a.alert_id,
            "rule_id": a.rule_id,
            "severity": a.severity,
            "zone": a.zone,
            "title": a.title,
            "explanation": a.explanation,
            "recommended_action": a.recommended_action,
            "timestamp": a.timestamp.strftime("%Y-%m-%d %H:%M"),
            "evidence_frame_ids": a.evidence_frame_ids,
        }
        for a in alerts
    ]


def tool_get_event_history(
    database: Database,
    session_id: str,
    *,
    event_type: str | None = None,
    zone: str | None = None,
) -> list[dict[str, Any]]:
    events = database.list_events(session_id, event_type=event_type, zone=zone)
    return [
        {
            "event_id": ev.event_id,
            "event_type": ev.event_type,
            "title": ev.title,
            "summary": ev.summary,
            "zone": ev.zone,
            "zones_visited": ev.zones_visited,
            "started_at": ev.started_at.strftime("%Y-%m-%d %H:%M"),
            "ended_at": ev.ended_at.strftime("%Y-%m-%d %H:%M"),
            "duration_sec": ev.duration_sec,
            "is_anomalous": ev.is_anomalous,
            "severity_hint": ev.severity_hint,
            "frame_ids": ev.frame_ids,
            "pattern_note": ev.pattern_note,
        }
        for ev in events
    ]


def tool_get_zone_details(
    zones: list[dict[str, Any]] | None = None,
    zone_id: str | None = None,
) -> list[dict[str, Any]]:
    active_zones = zones if zones is not None else load_zones()
    selected = (
        [z for z in active_zones if z.get("id") == zone_id]
        if zone_id
        else active_zones
    )
    return [
        {
            "id": z["id"],
            "name": z["name"],
            "type": z["type"],
            "restricted": bool(z.get("restricted")),
            "radius_m": z.get("radius_m"),
        }
        for z in selected
    ]


def tool_get_session_stats(database: Database, session_id: str) -> dict[str, Any]:
    frames = database.list_frames(session_id)
    alerts = database.list_alerts(session_id)
    entities = database.list_entities(session_id)

    obj_counts: dict[str, int] = {}
    stale_ids: list[str] = []
    min_bat: float | None = None
    low_bat_ids: list[str] = []

    for f in frames:
        if f.telemetry_stale:
            stale_ids.append(f.frame_id)
        if f.telemetry is not None:
            b = f.telemetry.battery_pct
            if min_bat is None or b < min_bat:
                min_bat = b
            if b < settings.low_battery_threshold_pct:
                low_bat_ids.append(f.frame_id)
        for o in f.objects:
            obj_counts[o.object_type] = obj_counts.get(o.object_type, 0) + o.count

    sev_counts: dict[str, int] = {}
    for a in alerts:
        sev_counts[a.severity] = sev_counts.get(a.severity, 0) + 1

    return {
        "frame_count": len(frames),
        "entity_count": len(entities),
        "alert_count": len(alerts),
        "alerts_by_severity": sev_counts,
        "object_sightings": obj_counts,
        "min_battery_pct": round(min_bat, 1) if min_bat is not None else None,
        "low_battery_frames": low_bat_ids,
        "stale_telemetry_frames": stale_ids,
    }


# ---------------------------------------------------------------------------
# Filter Extraction & Grounded Citation Guard
# ---------------------------------------------------------------------------

def _to_24h(hour: int, ampm: str | None) -> int:
    if not ampm:
        return hour % 24
    tag = ampm.lower()
    if tag == "am":
        return 0 if hour == 12 else hour
    return 12 if hour == 12 else hour + 12


def extract_query_filters(
    question: str,
    database: Database,
    session_id: str,
) -> dict[str, Any]:
    q_low = question.lower()
    filters: dict[str, Any] = {
        "zone": None,
        "object_type": None,
        "start_time": None,
        "end_time": None,
    }

    if "main gate" in q_low or "gate" in q_low:
        filters["zone"] = "main_gate"
    elif "warehouse" in q_low:
        filters["zone"] = "warehouse_restricted"
    elif "garage" in q_low or "driveway" in q_low:
        filters["zone"] = "garage"
    elif "perimeter" in q_low or "fence" in q_low:
        filters["zone"] = "perimeter_fence"
    elif "dock" in q_low:
        filters["zone"] = "dock_pad"

    if any(k in q_low for k in ("f150", "f-150", "ford", "truck", "pickup")):
        filters["object_type"] = "truck"
    elif re.search(r"\bvan\b", q_low):
        filters["object_type"] = "van"
    elif re.search(r"\b(?:sedan|car)\b", q_low):
        filters["object_type"] = "car"
    elif re.search(r"\bbackpack\b", q_low):
        filters["object_type"] = "backpack"
    elif re.search(r"\bsuitcase\b", q_low):
        filters["object_type"] = "suitcase"
    elif re.search(r"\bpackage\b", q_low):
        filters["object_type"] = "package"
    elif re.search(r"\bparcel\b", q_low):
        filters["object_type"] = "parcel"

    # Extract explicit time ranges like "between 9 AM and 12 PM"
    m_range = _TIME_RANGE_RE.search(q_low)
    frames = database.list_frames(session_id)
    if m_range and frames:
        base_date = frames[0].timestamp.date()
        h1 = _to_24h(int(m_range.group(1)), m_range.group(3))
        m1 = int(m_range.group(2) or 0)
        h2 = _to_24h(int(m_range.group(4)), m_range.group(6))
        m2 = int(m_range.group(5) or 0)
        t1 = datetime(base_date.year, base_date.month, base_date.day, h1, m1)
        t2 = datetime(base_date.year, base_date.month, base_date.day, h2, m2)
        if t2 < t1:
            t2 += timedelta(days=1)
        else:
            t2 += timedelta(minutes=5)  # inclusive end window (e.g., 12:00 exit frames)
        filters["start_time"] = t1
        filters["end_time"] = t2

    return filters


def extract_valid_citations(answer_text: str, valid_frame_ids: set[str]) -> list[str]:
    """Return unique cited frame IDs verified to exist in the retrieved evidence."""
    found = _FRAME_ID_RE.findall(answer_text)
    seen: list[str] = []
    for fid in found:
        if fid in valid_frame_ids and fid not in seen:
            seen.append(fid)
    return seen


def _detect_absent_subject(question: str, all_frames_text: str) -> str | None:
    """Detect concrete nouns/subjects queried that never appear anywhere in the session."""
    q_low = question.lower()
    unusual_subjects = (
        "helicopter",
        "boat",
        "airplane",
        "plane",
        "motorcycle",
        "bicycle",
        "dog",
        "cat",
        "fire",
        "smoke",
        "drone crash",
        "weapon",
        "gun",
        "ambulance",
        "police car",
        "red truck",
    )
    for subj in unusual_subjects:
        pat = re.compile(rf"\b{re.escape(subj)}s?\b")
        if pat.search(q_low) and pat.search(all_frames_text) is None:
            return subj
    return None


def _build_fallback_answer(
    *,
    question: str,
    absent_subject: str | None,
    entities: list[dict[str, Any]],
    events: list[dict[str, Any]],
    zone_details: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
    frames: list[dict[str, Any]],
    stats: dict[str, Any],
    filters: dict[str, Any],
) -> tuple[str, list[str]]:
    q_low = question.lower()

    if absent_subject:
        return (
            f"No recorded evidence in this session shows a {absent_subject}. "
            f"I checked all {stats['frame_count']} indexed frames and found no matching observations.",
            [],
        )

    # Zone / restricted policy lookup
    if zone_details and any(k in q_low for k in ("which zone", "zones are restricted", "restricted zone", "geofence", "what zones")):
        restricted = [z["name"] for z in zone_details if z["restricted"]]
        all_names = [z["name"] for z in zone_details]
        return (
            f"Monitored zones ({len(all_names)}): {', '.join(all_names)}. "
            f"**Restricted geofenced zone(s)**: {', '.join(restricted) if restricted else 'none'}.",
            [],
        )

    # Vehicle stay / duration question using Event-level memory
    if events and any(k in q_low for k in ("how long", "stay", "duration", "timeline", "what events", "events happened")):
        selected = events
        if filters["object_type"] in ("truck", "van", "car"):
            veh_evts = [e for e in events if e["event_type"] in ("vehicle_visit", "delivery_drop")]
            if veh_evts:
                selected = veh_evts
        # Prioritize anomalous events so critical incidents are never truncated behind routine ones
        ordered = sorted(
            selected,
            key=lambda e: (not e["is_anomalous"], e["started_at"]),
        )
        cites: list[str] = []
        lines: list[str] = []
        shown = ordered[:8]
        for ev in shown:
            dur_m = ev["duration_sec"] / 60.0
            dur_txt = f"{dur_m:.1f} min" if dur_m >= 1.0 else f"{int(ev['duration_sec'])}s"
            tag = " [anomalous]" if ev["is_anomalous"] else ""
            lines.append(f"**{ev['title']}**{tag} ({ev['started_at'].split(' ')[1]}–{ev['ended_at'].split(' ')[1]}, {dur_txt})")
            cites.extend(ev["frame_ids"][:2])
        unique_cites = list(dict.fromkeys(cites))[:8]
        cite_str = ", ".join(f"[Frame {fid}]" for fid in unique_cites)
        more_note = f" (showing {len(shown)} of {len(selected)})" if len(selected) > len(shown) else ""
        return (
            f"Recorded {len(selected)} lifecycle event{'s' if len(selected) != 1 else ''}{more_note}: "
            + "; ".join(lines)
            + (f" ({cite_str})." if cite_str else "."),
            unique_cites,
        )

    # Entity visit / repeat question (only when matched entities align with query intent)
    if entities and any(k in q_low for k in ("how many", "twice", "times", "return", "enter", "ford", "f150", "f-150")):
        ent = entities[0]
        if filters["zone"] and not any(
            k in q_low for k in ("ford", "f150", "f-150", "truck", "pickup", "van", "car", "sedan")
        ):
            zone_ents = [e for e in entities if filters["zone"] in e["zones_visited"]]
            if zone_ents:
                ent = zone_ents[0]
        fids = ent["frame_ids"]
        shown_fids = fids[:8]
        cite_str = ", ".join(f"[Frame {fid}]" for fid in shown_fids)
        zones_str = ", ".join(z.replace("_", " ") for z in ent["zones_visited"])
        frame_note = (
            f"{len(fids)} frames: {cite_str}"
            if len(shown_fids) == len(fids)
            else f"{len(fids)} frames, showing {len(shown_fids)}: {cite_str}"
        )
        return (
            f"{ent['name']} appeared with **{ent['visit_count']} distinct visit"
            f"{'s' if ent['visit_count'] != 1 else ''}** between {ent['first_seen']} and {ent['last_seen']} "
            f"across {zones_str} ({frame_note}).",
            shown_fids,
        )

    # Battery / telemetry health question
    if any(k in q_low for k in ("battery", "telemetry", "dropout", "signal", "stale", "rth")):
        bits: list[str] = []
        cites: list[str] = []
        if stats.get("stale_telemetry_frames"):
            s_ids = stats["stale_telemetry_frames"]
            bits.append(
                f"stale telemetry/signal dropout occurred on {', '.join(f'[Frame {fid}]' for fid in s_ids)}"
            )
            cites.extend(s_ids)
        if stats.get("low_battery_frames"):
            l_ids = stats["low_battery_frames"]
            bits.append(
                f"battery dropped to {stats['min_battery_pct']}% in flight at "
                f"{', '.join(f'[Frame {fid}]' for fid in l_ids)}"
            )
            cites.extend(l_ids)
        if bits:
            return "Yes — " + " and ".join(bits) + ".", cites
        return (
            f"No telemetry or battery anomalies were recorded across {stats['frame_count']} frames "
            f"(minimum battery: {stats.get('min_battery_pct')}%).",
            [],
        )

    # Midnight / gate / alert question
    if any(k in q_low for k in ("midnight", "night", "after hours", "suspicious", "alert", "anyone", "intruder", "loiter")):
        relevant = alerts
        if filters["zone"]:
            z_alerts = [a for a in alerts if a["zone"] == filters["zone"]]
            if z_alerts:
                relevant = z_alerts
        if "midnight" in q_low:
            m_alerts = [a for a in relevant if "00:" in a["timestamp"] or "loiter" in a["rule_id"]]
            if m_alerts:
                relevant = m_alerts
        if relevant:
            lines = []
            cites: list[str] = []
            for a in relevant[:3]:
                ev_str = ", ".join(f"[Frame {fid}]" for fid in a["evidence_frame_ids"])
                lines.append(f"**{a['severity']}**: {a['title']} ({ev_str})")
                cites.extend(a["evidence_frame_ids"])
            return "Yes — " + "; ".join(lines) + ".", list(dict.fromkeys(cites))
        return "No matching security alerts were recorded for that query.", []

    # Time range question ("between 9 AM and 12 PM")
    if filters["start_time"] and filters["end_time"]:
        if not frames:
            return "No frames were recorded during that time range.", []
        summary_lines = [
            f"{f['timestamp'].split(' ')[1]} {f['summary']} [Frame {f['frame_id']}]"
            for f in frames[:6]
        ]
        return (
            f"Found {len(frames)} frames in that time window: " + "; ".join(summary_lines),
            [f["frame_id"] for f in frames[:6]],
        )

    # Objects overview question ("What objects were in the video?")
    if any(k in q_low for k in ("what objects", "objects", "seen", "detected", "summary", "overview")):
        obj_counts = stats["object_sightings"]
        if not obj_counts:
            return f"No objects were detected across {stats['frame_count']} frames.", []
        obj_str = ", ".join(f"{k} ({v} sightings)" for k, v in obj_counts.items())
        # Cite frames that actually contain detected objects (not empty sky frames!)
        frames_with_objs = [f for f in frames if f.get("objects")]
        sample_cites = [f["frame_id"] for f in (frames_with_objs or frames)[:5]]
        cite_str = ", ".join(f"[Frame {fid}]" for fid in sample_cites)
        return (
            f"Across {stats['frame_count']} frames, the agent detected: {obj_str}. "
            f"Key examples: {cite_str}.",
            sample_cites,
        )

    # General fallback grounded in hybrid search results
    if not frames:
        return "No recorded evidence in this session matches your question.", []
    top = frames[:4]
    desc = "; ".join(f"{f['summary']} [Frame {f['frame_id']}]" for f in top)
    return f"Most relevant observations: {desc}", [f["frame_id"] for f in top]


def answer_question(
    database: Database,
    session_id: str,
    question: str,
    *,
    llm_client: LLMClient | None = None,
    zones: list[dict[str, Any]] | None = None,
    mode_override: Literal["live", "fallback", "hybrid"] | None = None,
) -> QAResponse:
    """Answer a follow-up question strictly from indexed DB evidence with validated citations."""
    client = llm_client or LLMClient()
    q_low = question.lower()
    filters = extract_query_filters(question, database, session_id)
    all_frames = database.list_frames(session_id)
    all_text = " ".join(f.searchable_text.lower() for f in all_frames)

    absent_subject = _detect_absent_subject(question, all_text)

    tools_used: list[str] = []
    evidence: dict[str, Any] = {}
    valid_frame_ids: set[str] = set()
    preview_frames: list[dict[str, Any]] = []

    # 1. Always collect session stats for grounded counts/health
    stats = tool_get_session_stats(database, session_id)
    tools_used.append("get_session_stats")
    evidence["stats"] = stats

    # 2. Entity history lookup matching the actual queried subject (never default blindly to "truck")
    entities: list[dict[str, Any]] = []
    entity_lookup: str | None = None
    if any(k in q_low for k in ("f150", "f-150", "ford")):
        entity_lookup = "blue_ford_f150"
    elif filters["object_type"]:
        entity_lookup = filters["object_type"]
    elif re.search(r"\b(?:person|people|someone|anyone|intruder|gardener|courier)\b", q_low):
        entity_lookup = "person"
    if entity_lookup:
        entities = tool_get_entity_history(database, session_id, entity_lookup)
        tools_used.append("get_entity_history")
        evidence["entities"] = entities
        for e in entities:
            valid_frame_ids.update(e["frame_ids"])

    # 3. Alerts lookup for threat/midnight/suspicious/battery questions
    alerts: list[dict[str, Any]] = []
    if any(k in q_low for k in ("alert", "midnight", "night", "suspicious", "critical", "emergency", "anyone", "intruder", "loiter", "battery", "telemetry", "dropout")):
        alerts = tool_list_alerts(database, session_id, zone=filters["zone"])
        tools_used.append("list_alerts")
        evidence["alerts"] = alerts
        for a in alerts:
            valid_frame_ids.update(a["evidence_frame_ids"])

    # 3b. Event-level lifecycle lookup for stay/duration/events questions
    events: list[dict[str, Any]] = []
    if any(k in q_low for k in ("event", "how long", "stay", "duration", "timeline", "happened", "visit", "activity")):
        events = tool_get_event_history(database, session_id, zone=filters["zone"])
        tools_used.append("get_event_history")
        evidence["events"] = events
        for ev in events:
            valid_frame_ids.update(ev["frame_ids"])

    # 3c. Zone & geofence metadata lookup
    zone_details: list[dict[str, Any]] = []
    if any(k in q_low for k in ("zone", "geofence", "restricted", "boundary", "policy")):
        zone_details = tool_get_zone_details(zones, zone_id=filters["zone"])
        tools_used.append("get_zone_details")
        evidence["zones"] = zone_details

    # 4. Hybrid frame search
    search_hits: list[dict[str, Any]] = []
    if not absent_subject:
        search_query = None if (filters["start_time"] and filters["end_time"]) else question
        if any(k in q_low for k in ("what objects", "overview")):
            search_query = None
        search_hits = tool_search_frames(
            database,
            session_id,
            query=search_query,
            zone=filters["zone"],
            object_type=filters["object_type"],
            start_time=filters["start_time"],
            end_time=filters["end_time"],
            top_k=12 if any(k in q_low for k in ("what objects", "overview")) else 8,
        )
        tools_used.append("search_frames")
        evidence["frames"] = search_hits
        for h in search_hits:
            valid_frame_ids.add(h["frame_id"])

    # Also validate low-battery / stale frame IDs returned by get_session_stats
    valid_frame_ids.update(stats.get("low_battery_frames", []))
    valid_frame_ids.update(stats.get("stale_telemetry_frames", []))

    # Build answer (LLM if available and not obviously absent, else deterministic grounded template)
    generated_by: Literal["llm", "fallback"] = "fallback"
    answer_text = ""
    cited: list[str] = []

    if not absent_subject:
        prompt = QA_SYSTEM_PROMPT.format(
            question=question,
            tools_used=", ".join(tools_used),
            evidence_json=json.dumps(evidence, separators=(",", ":")),
        )
        parsed = client.generate_json_safe(prompt, mode_override=mode_override)
        if parsed and parsed.get("answer"):
            answer_text = str(parsed["answer"]).strip()
            cited = extract_valid_citations(answer_text, valid_frame_ids)
            generated_by = "llm"

    if not answer_text:
        answer_text, raw_cites = _build_fallback_answer(
            question=question,
            absent_subject=absent_subject,
            entities=entities,
            events=events,
            zone_details=zone_details,
            alerts=alerts,
            frames=search_hits,
            stats=stats,
            filters=filters,
        )
        cited = [fid for fid in raw_cites if fid in valid_frame_ids]
        generated_by = "fallback"

    # Build evidence_preview cards for UI hover/click
    frame_lookup = {f.frame_id: f for f in all_frames}
    for fid in cited[:6]:
        f = frame_lookup.get(fid)
        if f is not None:
            preview_frames.append(
                {
                    "frame_id": f.frame_id,
                    "timestamp": f.timestamp.strftime("%Y-%m-%d %H:%M"),
                    "zone": f.zone,
                    "summary_line": f.summary_line,
                    "image_url": f.image_url,
                }
            )

    return QAResponse(
        answer=answer_text,
        cited_frame_ids=cited,
        tools_used=tools_used,
        evidence_preview=preview_frames,
        generated_by=generated_by,
    )
