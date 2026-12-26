from __future__ import annotations

from datetime import datetime

from app.rules import RuleEngine
from app.schemas import DetectedObject, EntityRecord, StructuredObservation, TelemetryPacket


def _engine() -> RuleEngine:
    return RuleEngine()


def test_restricted_zone_breach_fires_critical():
    obs = StructuredObservation(
        summary_line="Person inside warehouse",
        objects=[DetectedObject(object_type="person", foot_point_norm=(0.60, 0.24))],
        activity="breach",
        zone="warehouse_restricted",
    )
    ent = EntityRecord(
        entity_id="s:p",
        session_id="s",
        canonical_label="p",
        display_name="Unknown Person",
        object_type="person",
        first_seen="2026-12-26T23:18:00",
        last_seen="2026-12-26T23:18:00",
        zones_visited=["warehouse_restricted"],
        frame_ids=["F23"],
        positions=[(0.60, 0.24)],
        timestamps=[datetime(2026, 12, 26, 23, 18)],
    )
    matches = _engine().evaluate(
        obs,
        {"zone": "warehouse_restricted", "zone_obj": {"restricted": True}, "after_hours": True, "in_restricted_zone": True, "telemetry_stale": False},
        [ent],
        "F23",
    )
    assert any(m.rule_id == "restricted_zone_breach" and m.severity == "CRITICAL" for m in matches)


def test_midnight_person_at_gate_triggers_critical_loitering():
    pts = [(0.40, 0.80), (0.50, 0.80), (0.41, 0.81), (0.42, 0.80)]
    ts = [
        datetime(2026, 12, 27, 0, 1, 0),
        datetime(2026, 12, 27, 0, 2, 30),
        datetime(2026, 12, 27, 0, 4, 0),
        datetime(2026, 12, 27, 0, 5, 0),
    ]
    ent = EntityRecord(
        entity_id="s:loiter",
        session_id="s",
        canonical_label="loiter",
        display_name="Unknown Person",
        object_type="person",
        first_seen=ts[0],
        last_seen=ts[-1],
        zones_visited=["main_gate"],
        frame_ids=["F25", "F26", "F27", "F28"],
        positions=pts,
        timestamps=ts,
    )
    obs = StructuredObservation(
        summary_line="Person pacing",
        objects=[DetectedObject(object_type="person", foot_point_norm=pts[-1])],
        activity="loitering",
        zone="main_gate",
    )
    matches = _engine().evaluate(
        obs,
        {"zone": "main_gate", "zone_obj": {"restricted": False}, "after_hours": True, "in_restricted_zone": False, "telemetry_stale": False},
        [ent],
        "F28",
    )
    by_rule = {m.rule_id: m for m in matches}
    assert by_rule["after_hours_person"].severity == "CRITICAL"
    assert by_rule["loitering"].severity == "CRITICAL"


def test_daytime_gardener_straight_walk_zero_false_positives():
    obs = StructuredObservation(
        summary_line="Gardener walking",
        objects=[DetectedObject(object_type="person", whitelisted=True, foot_point_norm=(0.30, 0.56))],
        activity="walking",
        zone="garage",
    )
    ent = EntityRecord(
        entity_id="s:gardener",
        session_id="s",
        canonical_label="gardener",
        display_name="Gardener",
        object_type="person",
        first_seen="2026-12-26T08:15:00",
        last_seen="2026-12-26T08:15:30",
        zones_visited=["main_gate", "garage"],
        frame_ids=["F04", "F05", "F06"],
        positions=[(0.30, 0.80), (0.30, 0.72), (0.30, 0.56)],
        timestamps=[datetime(2026, 12, 26, 8, 15, 0), datetime(2026, 12, 26, 8, 15, 15), datetime(2026, 12, 26, 8, 15, 30)],
        whitelisted=True,
    )
    assert _engine().evaluate(obs, {"zone": "garage", "after_hours": False, "in_restricted_zone": False, "telemetry_stale": False}, [ent], "F06") == []


def test_repeat_vehicle_whitelisted_vs_unknown():
    obs = StructuredObservation(
        summary_line="Truck returning",
        objects=[DetectedObject(object_type="truck", color="blue", make_model="Ford F150")],
        activity="entering",
        zone="main_gate",
    )
    unknown = EntityRecord(
        entity_id="s:truck",
        session_id="s",
        canonical_label="blue_ford_f150",
        display_name="Blue Ford F150",
        object_type="truck",
        visit_count=2,
        first_seen="2026-12-26T09:00:00",
        last_seen="2026-12-26T16:40:00",
        zones_visited=["main_gate"],
        frame_ids=["F07", "F16"],
        whitelisted=False,
    )
    known = unknown.model_copy(update={"whitelisted": True})
    ctx = {"zone": "main_gate", "after_hours": False, "in_restricted_zone": False, "telemetry_stale": False}
    assert any(m.rule_id == "repeat_unknown_vehicle" for m in _engine().evaluate(obs, ctx, [unknown], "F16"))
    assert _engine().evaluate(obs, ctx, [known], "F16") == []


def test_abandoned_object_requires_no_person_and_dwell():
    bag_ent = EntityRecord(
        entity_id="s:bag",
        session_id="s",
        canonical_label="black_backpack",
        display_name="Black Backpack",
        object_type="backpack",
        first_seen="2026-12-26T14:10:00",
        last_seen="2026-12-26T14:14:00",
        zones_visited=["garage"],
        frame_ids=["F14", "F15"],
        timestamps=[datetime(2026, 12, 26, 14, 10), datetime(2026, 12, 26, 14, 14)],
    )
    ctx = {"zone": "garage", "after_hours": False, "in_restricted_zone": False, "telemetry_stale": False}
    alone = StructuredObservation(summary_line="Bag", objects=[DetectedObject(object_type="backpack")], activity="unattended", zone="garage")
    with_owner = StructuredObservation(summary_line="Bag with person", objects=[DetectedObject(object_type="backpack"), DetectedObject(object_type="person")], activity="clear", zone="garage")
    assert any(m.rule_id == "abandoned_object" for m in _engine().evaluate(alone, ctx, [bag_ent], "F15"))
    assert _engine().evaluate(with_owner, ctx, [bag_ent], "F15") == []


def test_crowd_threshold_boundary():
    ctx = {"zone": "perimeter_fence", "after_hours": False, "in_restricted_zone": False, "telemetry_stale": False}
    five = StructuredObservation(summary_line="5 people", objects=[DetectedObject(object_type="person", count=5)], activity="gathering", zone="perimeter_fence")
    three = StructuredObservation(summary_line="3 people", objects=[DetectedObject(object_type="person", count=3)], activity="gathering", zone="perimeter_fence")
    assert any(m.rule_id == "crowd_threshold" for m in _engine().evaluate(five, ctx, [], "F19"))
    assert _engine().evaluate(three, ctx, [], "F19") == []


def test_low_battery_only_alerts_in_flight():
    empty = StructuredObservation(summary_line="Drone", objects=[], activity="clear", zone="dock_pad")
    in_flight_low = TelemetryPacket(
        timestamp="2026-12-27T00:08:00", lat=18.5, lon=73.8, altitude_m=14.0,
        speed_ms=7.0, heading_deg=225.0, battery_pct=18.0,
        flight_status="in_flight", dock_status="launched",
    )
    charging_low = in_flight_low.model_copy(update={"flight_status": "standby", "dock_status": "charging"})
    assert any(m.severity == "HIGH" for m in _engine().evaluate(empty, {"zone": "dock_pad", "telemetry": in_flight_low, "telemetry_stale": False}, [], "F30"))
    assert _engine().evaluate(empty, {"zone": "dock_pad", "telemetry": charging_low, "telemetry_stale": False}, [], "F21") == []
