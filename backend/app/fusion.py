from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from app.config import Settings, settings as default_settings
from app.schemas import DetectedObject, FrameInput, TelemetryPacket, normalize_timestamp


def bind_telemetry(
    frame_ts: datetime | str,
    telemetry_packets: list[TelemetryPacket],
    window_sec: float = 5.0,
) -> tuple[TelemetryPacket | None, bool]:
    """Bind a frame timestamp to its nearest telemetry packet.

    Adapted from evISR_Intelligence/fusion_context/fusion.py (nearest-timestamp join).
    Returns (packet, telemetry_stale). When no packet falls inside window_sec,
    returns (last_known_packet_or_None, True) so downstream alerting stays resilient.
    """
    if not telemetry_packets:
        return None, True

    ts = normalize_timestamp(frame_ts)
    nearest = min(
        telemetry_packets,
        key=lambda pkt: abs((pkt.timestamp - ts).total_seconds()),
    )
    delta_sec = abs((nearest.timestamp - ts).total_seconds())
    if delta_sec <= window_sec:
        return nearest, False

    # Prefer the most recent packet prior to frame_ts as stale fallback
    prior = [p for p in telemetry_packets if p.timestamp <= ts]
    last_known = max(prior, key=lambda p: p.timestamp) if prior else nearest
    return last_known, True


def geo_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine great-circle distance in meters."""
    earth_radius_m = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = min(
        1.0,
        max(
            0.0,
            math.sin(d_phi / 2.0) ** 2
            + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2,
        ),
    )
    return 2.0 * earth_radius_m * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def resolve_zone(
    zone_hint: str | None,
    telemetry: TelemetryPacket | None,
    zones: list[dict[str, Any]],
) -> tuple[str, dict[str, Any] | None]:
    """Resolve the active property zone ID and zone definition dict."""
    zone_by_id = {z["id"]: z for z in zones}
    if zone_hint and zone_hint in zone_by_id:
        return zone_hint, zone_by_id[zone_hint]

    if telemetry is not None and zones:
        best_zone: dict[str, Any] | None = None
        best_dist = float("inf")
        for z in zones:
            dist = geo_distance_m(
                telemetry.lat, telemetry.lon, z["center_lat"], z["center_lon"]
            )
            if dist <= float(z.get("radius_m", 30.0)) and dist < best_dist:
                best_dist = dist
                best_zone = z
        if best_zone is not None:
            return best_zone["id"], best_zone

    fallback = zone_by_id.get("perimeter_fence")
    return "perimeter_fence", fallback


def point_in_polygon_norm(
    point: tuple[float, float],
    polygon: list[list[float]] | list[tuple[float, float]],
) -> bool:
    """Pure-Python ray-casting point-in-polygon check on normalized [0, 1] coords.

    Avoids shipping OpenCV solely for cv2.pointPolygonTest in cloud deployments.
    """
    if len(polygon) < 3:
        return False
    px, py = float(point[0]), float(point[1])
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = float(polygon[i][0]), float(polygon[i][1])
        xj, yj = float(polygon[j][0]), float(polygon[j][1])
        # Check horizontal ray intersection
        intersects = ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def compute_path_linearity(points: list[tuple[float, float]]) -> float:
    """Ratio of straight-line displacement to total path length in [0.0, 1.0].

    Note (intentional improvement over evISR_Intelligence/semantic_fusion.py):
    returns 0.0 (not 1.0) when len >= 2 and total_dist == 0.0, because a motionless
    person standing still at midnight is a loitering signal, not straight transit!
    """
    if len(points) < 2:
        return 1.0

    x0, y0 = points[0]
    xn, yn = points[-1]
    straight_dist = math.hypot(xn - x0, yn - y0)

    total_dist = 0.0
    for i in range(1, len(points)):
        x1, y1 = points[i - 1]
        x2, y2 = points[i]
        total_dist += math.hypot(x2 - x1, y2 - y1)

    if total_dist == 0.0:
        return 0.0

    return round(max(0.0, min(1.0, straight_dist / total_dist)), 4)


def compute_dwell_seconds(timestamps: list[datetime]) -> float:
    """Elapsed seconds between earliest and latest sighting of an entity."""
    if len(timestamps) < 2:
        return 0.0
    norm = [normalize_timestamp(t) for t in timestamps]
    return max(0.0, (max(norm) - min(norm)).total_seconds())


def is_after_hours(
    ts: datetime | str,
    start_hour: int = 22,
    end_hour: int = 5,
) -> bool:
    """Check whether timestamp falls inside the restricted overnight window."""
    dt = normalize_timestamp(ts)
    hour = dt.hour
    if start_hour > end_hour:
        return hour >= start_hour or hour < end_hour
    return start_hour <= hour < end_hour


def is_object_in_restricted_zone(
    objects: list[DetectedObject],
    resolved_zone_obj: dict[str, Any] | None,
    zones: list[dict[str, Any]],
) -> bool:
    """Check whether any person/vehicle footpoint falls inside a restricted zone."""
    restricted_zones = [z for z in zones if z.get("restricted")]
    threat_types = {"person", "truck", "car", "van", "suv", "vehicle"}

    for obj in objects:
        if obj.object_type not in threat_types or obj.whitelisted:
            continue
        if obj.foot_point_norm is not None:
            for rz in restricted_zones:
                if point_in_polygon_norm(obj.foot_point_norm, rz.get("polygon_norm", [])):
                    return True
        elif resolved_zone_obj and resolved_zone_obj.get("restricted"):
            return True
    return False


def build_fusion_context(
    frame: FrameInput,
    telemetry_packets: list[TelemetryPacket],
    zones: list[dict[str, Any]],
    *,
    cfg: Settings | None = None,
    objects: list[DetectedObject] | None = None,
) -> dict[str, Any]:
    """Build fused spatio-temporal context dict for downstream memory and rules."""
    active_cfg = cfg or default_settings
    telemetry, stale = bind_telemetry(
        frame.timestamp,
        telemetry_packets,
        window_sec=active_cfg.telemetry_stale_window_seconds,
    )
    zone_id, zone_obj = resolve_zone(frame.zone_hint, telemetry, zones)
    objs = objects if objects is not None else frame.detected_objects_hint
    after_hrs = is_after_hours(
        frame.timestamp,
        start_hour=active_cfg.after_hours_start,
        end_hour=active_cfg.after_hours_end,
    )
    in_restricted = is_object_in_restricted_zone(objs, zone_obj, zones)

    return {
        "zone": zone_id,
        "zone_obj": zone_obj,
        "telemetry": telemetry,
        "telemetry_stale": stale,
        "after_hours": after_hrs,
        "in_restricted_zone": in_restricted,
    }
