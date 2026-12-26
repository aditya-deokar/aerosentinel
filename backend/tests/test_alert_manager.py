from __future__ import annotations

from datetime import datetime

from app.alert_manager import AlertManager
from app.db import Database
from app.rules import RuleMatch


def test_event_time_cooldown_merges_evidence_frames(temp_db: Database):
    am = AlertManager(database=temp_db)
    base_match = RuleMatch(
        rule_id="after_hours_person",
        alert_type="After-Hours Intrusion",
        severity="HIGH",
        zone="main_gate",
        title="Person at main gate",
        reason="After-hours detection",
        entity_key="person_gate",
        recommended_action_default="Check gate.",
        evidence_frame_ids=[],
    )
    times = [
        ("F25", datetime(2026, 12, 27, 0, 1, 0), "HIGH"),
        ("F26", datetime(2026, 12, 27, 0, 2, 30), "HIGH"),
        ("F27", datetime(2026, 12, 27, 0, 4, 0), "CRITICAL"),  # escalates!
        ("F28", datetime(2026, 12, 27, 0, 5, 0), "CRITICAL"),
    ]
    flags = []
    for fid, ts, sev in times:
        m = RuleMatch(**{**base_match.__dict__, "severity": sev})
        _alert, is_new = am.process_match(session_id="s1", match=m, frame_id=fid, event_ts=ts)
        flags.append(is_new)

    assert flags == [True, False, False, False]
    alerts = temp_db.list_alerts("s1")
    assert len(alerts) == 1
    assert alerts[0].evidence_frame_ids == ["F25", "F26", "F27", "F28"]
    assert alerts[0].severity == "CRITICAL"


def test_separate_event_times_beyond_cooldown_create_separate_alerts(temp_db: Database):
    """Fast replay processing 2 events 1ms apart in wall-clock time must respect event timestamps."""
    am = AlertManager(database=temp_db)
    m = RuleMatch(
        rule_id="after_hours_person",
        alert_type="After-Hours Intrusion",
        severity="CRITICAL",
        zone="main_gate",
        title="Person at gate",
        reason="Detected",
        entity_key="person_gate",
        recommended_action_default="Inspect.",
        evidence_frame_ids=[],
    )
    _, new1 = am.process_match(session_id="s1", match=m, frame_id="A1", event_ts=datetime(2026, 12, 26, 23, 0))
    _, new2 = am.process_match(session_id="s1", match=m, frame_id="A2", event_ts=datetime(2026, 12, 27, 1, 0))
    assert new1 is True and new2 is True
    assert len(temp_db.list_alerts("s1")) == 2


def test_repeat_vehicle_dedupes_across_zones_and_escalation_reopens_ack(temp_db: Database):
    am = AlertManager(database=temp_db)
    m_gate = RuleMatch(
        rule_id="repeat_unknown_vehicle",
        alert_type="Repeat Unknown Vehicle",
        severity="MEDIUM",
        zone="main_gate",
        title="Blue Ford F150 returned (Visit #2)",
        reason="Visit #2 at gate",
        entity_key="blue_ford_f150",
        recommended_action_default="Verify plate.",
        evidence_frame_ids=["F16"],
    )
    a1, is_new1 = am.process_match(
        session_id="s1", match=m_gate, frame_id="F16", event_ts=datetime(2026, 12, 26, 16, 40)
    )
    assert is_new1 is True
    temp_db.acknowledge_alert(a1.alert_id, True)

    m_garage = RuleMatch(**{**m_gate.__dict__, "zone": "garage", "severity": "HIGH", "evidence_frame_ids": ["F17"]})
    a2, is_new2 = am.process_match(
        session_id="s1", match=m_garage, frame_id="F17", event_ts=datetime(2026, 12, 26, 16, 42)
    )
    assert is_new2 is False
    assert a2.alert_id == a1.alert_id
    assert a2.evidence_frame_ids == ["F16", "F17"]
    assert a2.severity == "HIGH"
    assert a2.acknowledged is False
