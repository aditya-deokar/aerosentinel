from __future__ import annotations

from app.db import Database
from app.entities import update_session_entities
from app.schemas import DetectedObject


def test_blue_ford_f150_resolves_to_exactly_two_visits(seeded_db: Database):
    truck = seeded_db.get_entity_by_label("demo-24h", "blue_ford_f150")
    assert truck is not None
    assert truck.display_name == "Blue Ford F150"
    assert truck.visit_count == 2
    assert truck.frame_ids == ["F07", "F08", "F09", "F12", "F13", "F16", "F17", "F18"]
    assert truck.zones_visited == ["main_gate", "garage"]


def test_parked_vehicle_exit_does_not_double_count_visit(temp_db: Database):
    truck_obj = DetectedObject(object_type="truck", color="blue", make_model="Ford F150")
    update_session_entities(database=temp_db, session_id="s1", frame_id="A1", event_ts="2026-12-26T09:00:00", zone="main_gate", objects=[truck_obj], activity="entering")
    update_session_entities(database=temp_db, session_id="s1", frame_id="A2", event_ts="2026-12-26T09:05:00", zone="garage", objects=[truck_obj], activity="parked")
    # Leaving 3 hours later must NOT increment visit_count
    after_exit = update_session_entities(database=temp_db, session_id="s1", frame_id="A3", event_ts="2026-12-26T12:00:00", zone="main_gate", objects=[truck_obj], activity="exiting")
    assert after_exit[0].visit_count == 1
    # Returning 4 hours later MUST increment visit_count to 2
    after_return = update_session_entities(database=temp_db, session_id="s1", frame_id="A4", event_ts="2026-12-26T16:00:00", zone="main_gate", objects=[truck_obj], activity="entering")
    assert after_return[0].visit_count == 2


def test_normal_frames_have_zero_alerts(seeded_db: Database):
    for fid in ("F01", "F02", "F03", "F04", "F05", "F06", "F10", "F11", "F12", "F13", "F21", "F22"):
        frame = seeded_db.get_frame_by_id("demo-24h", fid)
        assert frame is not None
        assert frame.alert_ids == [], f"Unexpected false positive on {fid}: {frame.alert_ids}"


def test_negation_phrases_do_not_create_phantom_objects(seeded_db: Database):
    from app.agent.llm import fallback_extract_observation
    from app.entities import _slug
    from app.schemas import FrameInput

    assert seeded_db.get_frame_by_id("demo-24h", "F01").objects == []
    assert seeded_db.get_frame_by_id("demo-24h", "F02").objects == []

    neg = FrameInput(
        frame_id="N1",
        session_id="s",
        timestamp="2026-12-26T12:00:00",
        description="No blue Ford F150 seen; empty driveway, no unattended backpack.",
    )
    assert fallback_extract_observation(neg).objects == []

    substr = FrameInput(
        frame_id="N2",
        session_id="s",
        timestamp="2026-12-26T12:00:00",
        description="Gardener carrying shears past garbage cans on canvas.",
    )
    assert [o.object_type for o in fallback_extract_observation(substr).objects] == ["person"]

    departed = FrameInput(
        frame_id="N3",
        session_id="s",
        timestamp="2026-12-26T12:00:00",
        description="Blue Ford F150 departed the driveway.",
    )
    assert fallback_extract_observation(departed).activity == "exiting"
    assert _slug("Ford F-150") == _slug("Ford F150")
