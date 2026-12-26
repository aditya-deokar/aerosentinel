from __future__ import annotations

from datetime import datetime

from app.fusion import (
    bind_telemetry,
    build_fusion_context,
    compute_dwell_seconds,
    compute_path_linearity,
    geo_distance_m,
    is_after_hours,
    point_in_polygon_norm,
    resolve_zone,
)
from app.schemas import TelemetryPacket
from app.simulator import load_demo_session


def test_bind_telemetry_nearest_and_stale():
    _, frames, telemetry, _ = load_demo_session()
    # Exact match on F07
    pkt, stale = bind_telemetry(frames[6].timestamp, telemetry, window_sec=5.0)
    assert pkt is not None and stale is False
    assert pkt.timestamp == frames[6].timestamp

    # Intentional gap on F29 (60s since F28)
    pkt29, stale29 = bind_telemetry(frames[28].timestamp, telemetry, window_sec=5.0)
    assert stale29 is True
    assert pkt29 is not None  # falls back gracefully to last-known packet

    # Empty telemetry list never crashes
    none_pkt, none_stale = bind_telemetry(frames[0].timestamp, [])
    assert none_pkt is None and none_stale is True


def test_polygon_point_in_zone(zones):
    wh_poly = next(z["polygon_norm"] for z in zones if z["id"] == "warehouse_restricted")
    assert point_in_polygon_norm((0.60, 0.24), wh_poly) is True
    assert point_in_polygon_norm((0.15, 0.85), wh_poly) is False
    assert point_in_polygon_norm((0.50, 0.50), []) is False


def test_path_linearity_distinguishes_pacing_stationary_and_transit():
    assert compute_path_linearity([(0.5, 0.5), (0.5, 0.5)]) == 0.0
    assert compute_path_linearity([(0.1, 0.1), (0.2, 0.1), (0.11, 0.1), (0.19, 0.1)]) < 0.35
    assert compute_path_linearity([(0.0, 0.0), (0.2, 0.0), (0.4, 0.0), (0.6, 0.0)]) == 1.0
    assert compute_path_linearity([(0.4, 0.4)]) == 1.0


def test_after_hours_midnight_wrap_around():
    assert is_after_hours("2026-12-26T22:00:00") is True
    assert is_after_hours("2026-12-26T23:18:00") is True
    assert is_after_hours("2026-12-27T00:01:00") is True
    assert is_after_hours("2026-12-27T04:59:00") is True
    assert is_after_hours("2026-12-27T05:00:00") is False
    assert is_after_hours("2026-12-26T09:00:00") is False
    assert is_after_hours("2026-12-26T21:59:00") is False


def test_dwell_and_geo_distance_and_zone_resolver(zones):
    dwell = compute_dwell_seconds([datetime(2026, 12, 27, 0, 1), datetime(2026, 12, 27, 0, 5)])
    assert dwell == 240.0
    assert geo_distance_m(18.52040, 73.85670, 18.52125, 73.85720) > 100.0
    tel = TelemetryPacket(
        timestamp="2026-12-26T09:00:00",
        lat=18.52065,
        lon=73.85710,
        altitude_m=24.0,
        speed_ms=4.0,
        heading_deg=0.0,
        battery_pct=82.0,
    )
    zid, zobj = resolve_zone(None, tel, zones)
    assert zid == "main_gate" and zobj is not None


def test_build_fusion_context_on_restricted_breach(zones):
    _, frames, telemetry, _ = load_demo_session()
    ctx = build_fusion_context(frames[22], telemetry, zones)  # F23
    assert ctx["in_restricted_zone"] is True
    assert ctx["after_hours"] is True
    assert ctx["telemetry_stale"] is False


def test_geo_distance_antipodal_does_not_raise():
    assert geo_distance_m(0.0, 0.0, 0.0, 180.0) > 19_000_000.0
