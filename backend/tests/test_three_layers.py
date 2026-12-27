from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agent.llm import _load_local_frame_bytes
from app.agent.pipeline import AeroSentinelPipeline
from app.agent.qa_agent import answer_question
from app.alert_manager import AlertManager
from app.db import Database
from app.rules import RuleMatch
from app.schemas import DetectedObject, FrameInput, TelemetryPacket
from app.simulator import load_demo_session


def test_bbox_norm_validation():
    ok = DetectedObject(
        object_type="truck",
        subtype="pickup_truck",
        bbox_norm=(0.1, 0.2, 0.5, 0.8),
        attribute_confidence=0.84,
    )
    assert ok.bbox_norm == (0.1, 0.2, 0.5, 0.8)

    with pytest.raises(ValidationError):
        DetectedObject(object_type="truck", bbox_norm=(0.6, 0.2, 0.4, 0.8))

    with pytest.raises(ValidationError):
        DetectedObject(object_type="truck", bbox_norm=(-0.1, 0.2, 0.5, 0.8))


def test_local_frame_bytes_guards_path_traversal():
    loaded = _load_local_frame_bytes("/aerial_frames/av_009.jpg")
    assert loaded is not None
    raw, mime = loaded
    assert mime == "image/jpeg" and len(raw) > 1000

    assert _load_local_frame_bytes("/aerial_frames/../config.py") is None
    assert _load_local_frame_bytes("/aerial_frames/..\\..\\secrets.txt") is None
    assert _load_local_frame_bytes("http://example.com/av_009.jpg") is None
    assert _load_local_frame_bytes("/aerial_frames/does_not_exist.jpg") is None


def test_conditional_langgraph_routing_and_decision_trace(temp_db: Database):
    meta, frames, telemetry, _gt = load_demo_session()
    pipe = AeroSentinelPipeline(database=temp_db)
    results = pipe.process_session(
        session_id=meta["id"],
        session_name=meta["name"],
        mode="simulated",
        frames=frames,
        telemetry_stream=telemetry,
        llm_mode="fallback",
        reset=True,
    )
    by_id = {r.frame.frame_id: r for r in results}
    # Quiet / authorized frames take persist_only branch
    for fid in ("F01", "F02", "F04", "F05", "F06", "F10", "F11", "F21"):
        assert by_id[fid].decision_route == "persist_only"
        assert by_id[fid].alerts == []

    # Threat frames take escalate_alert branch and attach 4-layer decision_trace
    for fid in ("F23", "F27", "F30"):
        assert by_id[fid].decision_route == "escalate_alert"
        assert len(by_id[fid].alerts) >= 1
        alert, _is_new = by_id[fid].alerts[0]
        trace = alert.decision_trace
        assert trace is not None
        assert set(trace.keys()) >= {"perception", "temporal", "policy", "action"}
        assert trace["action"]["route"] == "escalate_alert"


def test_event_level_memory_lifecycle_and_authorized_events(seeded_db: Database):
    events = seeded_db.list_events("demo-24h")
    assert len(events) >= 7

    # Authorized gardener produces a non-anomalous routine transit event
    gardener = next(e for e in events if e.event_type == "authorized_transit")
    assert gardener.is_anomalous is False
    assert gardener.duration_sec == 30.0

    # Blue Ford F150 produces Visit #1 (normal) and Visit #2 (anomalous repeat)
    v1 = next(e for e in events if "Visit #1" in e.title and "Blue Ford F150" in e.title)
    v2 = next(e for e in events if "Visit #2" in e.title and "Blue Ford F150" in e.title)
    assert v1.is_anomalous is False and v1.duration_sec > 3600
    assert v2.is_anomalous is True and v2.severity_hint == "MEDIUM"
    assert v2.pattern_note and "Visit #2" in v2.pattern_note


def test_alert_manager_hydrates_cooldown_after_restart(temp_db: Database):
    ts = datetime(2026, 12, 27, 0, 1, 0)
    match = RuleMatch(
        rule_id="after_hours_person",
        alert_type="After-Hours Intrusion",
        severity="CRITICAL",
        zone="main_gate",
        title="Person detected after hours at main gate",
        reason="Test intrusion",
        entity_key="person_gate_test",
        recommended_action_default="Notify guard",
        evidence_frame_ids=["F25"],
        entity_id="s1:person_gate_test",
    )
    mgr1 = AlertManager(database=temp_db)
    a1, is_new1 = mgr1.process_match(
        session_id="s1", match=match, frame_id="F25", event_ts=ts
    )
    assert is_new1 is True

    # Simulate restart with a brand-new AlertManager instance (empty in-memory dict)
    mgr2 = AlertManager(database=temp_db)
    restored = mgr2.hydrate_from_db("s1")
    assert restored == 1
    a2, is_new2 = mgr2.process_match(
        session_id="s1",
        match=match,
        frame_id="F26",
        event_ts=ts + timedelta(seconds=90),
    )
    assert is_new2 is False
    assert a2.alert_id == a1.alert_id
    assert a2.evidence_frame_ids == ["F25", "F26"]


def test_qa_new_event_and_zone_tools(seeded_db: Database):
    r_zones = answer_question(
        seeded_db, "demo-24h", "Which zones are restricted?", mode_override="fallback"
    )
    assert "get_zone_details" in r_zones.tools_used
    assert "Warehouse (Restricted)" in r_zones.answer

    r_events = answer_question(
        seeded_db, "demo-24h", "What events happened today?", mode_override="fallback"
    )
    assert "get_event_history" in r_events.tools_used
    assert len(r_events.cited_frame_ids) >= 1


def test_events_and_policies_endpoints(seeded_client: TestClient):
    pol = seeded_client.get("/api/policies")
    assert pol.status_code == 200
    assert len(pol.json()["policies"]) == 7

    sessions = {s["id"]: s for s in seeded_client.get("/api/sessions").json()["sessions"]}
    assert sessions["demo-24h"]["event_count"] >= 7
    assert sessions["aerial-sample-1"]["event_count"] >= 5

    evts = seeded_client.get("/api/sessions/aerial-sample-1/events")
    assert evts.status_code == 200
    assert evts.json()["count"] >= 5

    anom = seeded_client.get("/api/sessions/aerial-sample-1/events?anomalous_only=true")
    assert anom.status_code == 200
    assert all(e["is_anomalous"] is True for e in anom.json()["events"])

    assert seeded_client.get("/api/sessions/missing/events").status_code == 404

    # Verify aerial bbox_norm survives DB roundtrip
    av03 = seeded_client.get("/api/sessions/aerial-sample-1/frames/AV03").json()["frame"]
    assert av03["objects"][0]["bbox_norm"] == [0.47, 0.645, 0.615, 0.9]
