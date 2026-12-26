from __future__ import annotations

import json
import math
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from app.schemas import DetectedObject, FrameInput, TelemetryPacket, normalize_timestamp

DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_ZONES_PATH = DATA_DIR / "property_zones.json"
DEFAULT_DEMO_SESSION_PATH = DATA_DIR / "demo_session.json"

InjectKind = Literal["midnight_intruder", "repeat_truck", "warehouse_breach", "low_battery"]


def load_zones(path: Path | None = None) -> list[dict[str, Any]]:
    """Load property zones with normalized polygons, map rects, and geo centers."""
    target = path or DEFAULT_ZONES_PATH
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_demo_session(
    path: Path | None = None,
) -> tuple[dict[str, Any], list[FrameInput], list[TelemetryPacket], dict[str, dict[str, Any]]]:
    """Load demo_session.json into (meta, frames, telemetry, ground_truth_by_frame_id).

    Ground truth is intentionally returned separately so runtime pipeline code never sees it.
    """
    target = path or DEFAULT_DEMO_SESSION_PATH
    with target.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    session_meta: dict[str, Any] = raw["session"]
    frames: list[FrameInput] = []
    telemetry: list[TelemetryPacket] = []
    ground_truth: dict[str, dict[str, Any]] = {}

    for item in raw["frames"]:
        frame = FrameInput(
            frame_id=item["frame_id"],
            session_id=item.get("session_id", session_meta["id"]),
            timestamp=item["timestamp"],
            source=item.get("source", "sim_text"),
            description=item["description"],
            image_url=item.get("image_url"),
            zone_hint=item.get("zone_hint"),
            detected_objects_hint=[
                DetectedObject(**o) for o in item.get("detected_objects_hint", [])
            ],
        )
        frames.append(frame)
        if item.get("telemetry") is not None:
            telemetry.append(TelemetryPacket(**item["telemetry"]))
        if item.get("ground_truth") is not None:
            ground_truth[frame.frame_id] = item["ground_truth"]

    return session_meta, frames, telemetry, ground_truth


def make_waypoint_loop(center_lat: float, center_lon: float, radius_deg: float = 0.0005) -> list[tuple[float, float]]:
    """Square patrol route ported from UAV-Dashboard/backend/simulator.js."""
    return [
        (center_lat + radius_deg, center_lon - radius_deg),
        (center_lat + radius_deg, center_lon + radius_deg),
        (center_lat - radius_deg, center_lon + radius_deg),
        (center_lat - radius_deg, center_lon - radius_deg),
    ]


def generate_patrol_telemetry(
    start_ts: datetime,
    count: int,
    *,
    interval_sec: float = 2.0,
    center_lat: float = 18.52080,
    center_lon: float = 73.85710,
    base_altitude_m: float = 34.0,
    start_battery_pct: float = 96.0,
    battery_drain_per_tick: float = 0.35,
    seed: int = 42,
) -> list[TelemetryPacket]:
    """Generate deterministic smooth telemetry along a patrol loop using seeded Random."""
    rng = random.Random(seed)
    route = make_waypoint_loop(center_lat, center_lon, radius_deg=0.00045)
    target_idx = 1
    lat, lon = route[0]
    alt = base_altitude_m
    speed = 7.5
    battery = start_battery_pct
    packets: list[TelemetryPacket] = []

    for i in range(count):
        t_lat, t_lon = route[target_idx]
        d_lat = t_lat - lat
        d_lon = t_lon - lon
        dist = math.hypot(d_lat, d_lon)
        step = 0.00018
        if dist < step:
            lat, lon = t_lat, t_lon
            target_idx = (target_idx + 1) % len(route)
        else:
            lat += (d_lat / dist) * step
            lon += (d_lon / dist) * step

        heading = (math.degrees(math.atan2(d_lon, d_lat)) + 360.0) % 360.0
        speed = max(3.0, min(12.0, speed + (rng.random() - 0.5) * 0.8))
        alt = max(18.0, min(48.0, alt + (rng.random() - 0.5) * 1.2))
        battery = max(10.0, battery - battery_drain_per_tick)

        packets.append(
            TelemetryPacket(
                timestamp=normalize_timestamp(start_ts) + timedelta(seconds=i * interval_sec),
                drone_id="drone-1",
                lat=round(lat, 6),
                lon=round(lon, 6),
                altitude_m=round(alt, 1),
                speed_ms=round(speed, 1),
                heading_deg=round(heading, 1),
                battery_pct=round(battery, 1),
                flight_status="in_flight",
                dock_status="launched",
            )
        )
    return packets


def build_injected_event(
    kind: InjectKind,
    *,
    session_id: str,
    base_ts: datetime | None = None,
    seq_offset: int = 1,
) -> tuple[list[FrameInput], list[TelemetryPacket]]:
    """Construct live emergency/scenario frames for interactive dashboard injection."""
    ts = normalize_timestamp(base_ts or datetime(2026, 12, 27, 0, 15, 0))
    prefix = f"INJ{seq_offset:02d}"

    if kind == "midnight_intruder":
        # 3 pacing frames over 4 minutes -> triggers after_hours_person + loitering deduped!
        frames = [
            FrameInput(
                frame_id=f"{prefix}A",
                session_id=session_id,
                timestamp=ts,
                source="injected",
                zone_hint="main_gate",
                description="Injected event: unknown person approaching main gate keypad after midnight.",
                detected_objects_hint=[
                    DetectedObject(
                        object_type="person",
                        count=1,
                        confidence=0.95,
                        track_key=f"inj_loiter_{seq_offset}",
                        foot_point_norm=(0.38, 0.81),
                    )
                ],
            ),
            FrameInput(
                frame_id=f"{prefix}B",
                session_id=session_id,
                timestamp=ts + timedelta(seconds=110),
                source="injected",
                zone_hint="main_gate",
                description="Injected event: same person pacing sideways across main gate driveway.",
                detected_objects_hint=[
                    DetectedObject(
                        object_type="person",
                        count=1,
                        confidence=0.96,
                        track_key=f"inj_loiter_{seq_offset}",
                        foot_point_norm=(0.51, 0.81),
                    )
                ],
            ),
            FrameInput(
                frame_id=f"{prefix}C",
                session_id=session_id,
                timestamp=ts + timedelta(seconds=210),
                source="injected",
                zone_hint="main_gate",
                description="Injected event: same person still loitering at main gate after 3.5 minutes.",
                detected_objects_hint=[
                    DetectedObject(
                        object_type="person",
                        count=1,
                        confidence=0.97,
                        track_key=f"inj_loiter_{seq_offset}",
                        foot_point_norm=(0.40, 0.80),
                    )
                ],
            ),
        ]
        telemetry = [
            TelemetryPacket(
                timestamp=f.timestamp,
                lat=18.52065,
                lon=73.85710,
                altitude_m=20.0,
                speed_ms=1.2,
                heading_deg=180.0,
                battery_pct=max(22.0, 48.0 - i * 1.0),
                flight_status="in_flight",
                dock_status="launched",
            )
            for i, f in enumerate(frames)
        ]
        return frames, telemetry

    if kind == "repeat_truck":
        frames = [
            FrameInput(
                frame_id=prefix,
                session_id=session_id,
                timestamp=ts + timedelta(hours=1),
                source="injected",
                zone_hint="main_gate",
                description="Injected event: Blue Ford F150 pickup truck returned to the main gate again.",
                detected_objects_hint=[
                    DetectedObject(
                        object_type="truck",
                        color="blue",
                        make_model="Ford F150",
                        count=1,
                        confidence=0.97,
                        foot_point_norm=(0.44, 0.84),
                        whitelisted=False,
                    )
                ],
            )
        ]
        telemetry = [
            TelemetryPacket(
                timestamp=frames[0].timestamp,
                lat=18.52065,
                lon=73.85710,
                altitude_m=24.0,
                speed_ms=4.5,
                heading_deg=15.0,
                battery_pct=61.0,
                flight_status="in_flight",
                dock_status="launched",
            )
        ]
        return frames, telemetry

    if kind == "warehouse_breach":
        frames = [
            FrameInput(
                frame_id=prefix,
                session_id=session_id,
                timestamp=ts,
                source="injected",
                zone_hint="warehouse_restricted",
                description="Injected event: unauthorized person breached restricted warehouse perimeter zone.",
                detected_objects_hint=[
                    DetectedObject(
                        object_type="person",
                        count=1,
                        confidence=0.96,
                        track_key=f"inj_wh_{seq_offset}",
                        foot_point_norm=(0.58, 0.22),
                        whitelisted=False,
                    )
                ],
            )
        ]
        telemetry = [
            TelemetryPacket(
                timestamp=frames[0].timestamp,
                lat=18.52125,
                lon=73.85720,
                altitude_m=19.0,
                speed_ms=2.2,
                heading_deg=20.0,
                battery_pct=55.0,
                flight_status="in_flight",
                dock_status="launched",
            )
        ]
        return frames, telemetry

    if kind == "low_battery":
        frames = [
            FrameInput(
                frame_id=prefix,
                session_id=session_id,
                timestamp=ts,
                source="injected",
                zone_hint="dock_pad",
                description="Injected event: drone battery critically low at 15% while in flight; triggering RTH.",
            )
        ]
        telemetry = [
            TelemetryPacket(
                timestamp=frames[0].timestamp,
                lat=18.52048,
                lon=73.85678,
                altitude_m=16.0,
                speed_ms=8.0,
                heading_deg=225.0,
                battery_pct=15.0,
                flight_status="in_flight",
                dock_status="launched",
            )
        ]
        return frames, telemetry

    raise ValueError(f"Unsupported inject kind: {kind}")
