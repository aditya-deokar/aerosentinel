#!/usr/bin/env python3
"""Offline aerial video keyframe extraction for AeroSentinel (Mode B).

Extracts resized JPEG keyframes from a drone MP4 clip using OpenCV (if installed)
or ffmpeg (zero extra Python deps), optionally runs YOLOv8 + ByteTrack
(adapted from hawkeye-lite/src/detector.py using normalized foot_point_norm),
optionally captions frames via Gemini Flash Vision, pairs smooth simulated
telemetry ticks, and writes backend/app/data/aerial_precomputed.json.

Usage:
    python backend/scripts/extract_aerial_video.py \
        --video ../flytbase-ahc-swe-qa-hackathon/video/samples/sample-1.mp4 \
        --out-json backend/app/data/aerial_precomputed.json \
        --out-frames frontend/public/aerial_frames \
        --interval-sec 2.5 \
        --max-frames 12
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas import DetectedObject, FrameInput, TelemetryPacket  # noqa: E402
from app.simulator import generate_patrol_telemetry  # noqa: E402


def _extract_with_cv2(
    video_path: Path, out_dir: Path, interval_sec: float, max_frames: int, max_width: int
) -> list[tuple[float, Path]]:
    import cv2  # type: ignore[import-not-found]

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video with OpenCV: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, int(round(fps * interval_sec)))
    saved: list[tuple[float, Path]] = []
    idx = 0
    out_idx = 1

    while out_idx <= max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step == 0:
            h, w = frame.shape[:2]
            if w > max_width:
                scale = max_width / float(w)
                frame = cv2.resize(frame, (max_width, int(round(h * scale))))
            out_path = out_dir / f"av_{out_idx:03d}.jpg"
            cv2.imwrite(str(out_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            saved.append((round(idx / fps, 2), out_path))
            out_idx += 1
        idx += 1
    cap.release()
    return saved


def _extract_with_ffmpeg(
    video_path: Path, out_dir: Path, interval_sec: float, max_frames: int, max_width: int
) -> list[tuple[float, Path]]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Neither OpenCV (cv2) nor ffmpeg is available on PATH.")

    pattern = str(out_dir / "av_%03d.jpg")
    fps_expr = f"1/{interval_sec}"
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(video_path),
        "-vf",
        f"fps={fps_expr},scale='min({max_width},iw)':-2",
        "-frames:v",
        str(max_frames),
        "-q:v",
        "5",
        pattern,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed (exit {proc.returncode}): {proc.stderr.strip()}")

    saved: list[tuple[float, Path]] = []
    for i, jpg in enumerate(sorted(out_dir.glob("av_*.jpg"))):
        saved.append((round(i * interval_sec, 2), jpg))
    return saved[:max_frames]


def _run_optional_yolo(frames: list[tuple[float, Path]], weights: str) -> dict[Path, list[DetectedObject]]:
    """Optional YOLOv8 + ByteTrack extraction (normalized foot_point_norm)."""
    try:
        from ultralytics import YOLO  # type: ignore[import-not-found]
    except ImportError:
        print("[warn] ultralytics not installed; skipping YOLO detection.")
        return {}

    model = YOLO(weights)
    names = model.names
    results_map: dict[Path, list[DetectedObject]] = {}
    for _t, path in frames:
        res = model.track(
            str(path),
            persist=True,
            tracker="bytetrack.yaml",
            conf=0.30,
            verbose=False,
        )[0]
        h, w = res.orig_shape[:2]
        dets: list[DetectedObject] = []
        if res.boxes is not None and len(res.boxes) > 0:
            ids = (
                res.boxes.id.int().cpu().tolist()
                if res.boxes.id is not None
                else [-1] * len(res.boxes)
            )
            for box, tid in zip(res.boxes, ids):
                cls_id = int(box.cls.item())
                x1, _y1, x2, y2 = box.xyxy[0].cpu().tolist()
                foot_x = max(0.0, min(1.0, ((x1 + x2) / 2.0) / float(w)))
                foot_y = max(0.0, min(1.0, y2 / float(h)))
                dets.append(
                    DetectedObject(
                        object_type=str(names.get(cls_id, cls_id)).lower(),
                        count=1,
                        confidence=round(float(box.conf.item()), 3),
                        track_key=f"yolo_{tid}" if tid >= 0 else None,
                        foot_point_norm=(round(foot_x, 4), round(foot_y, 4)),
                    )
                )
        results_map[path] = dets
    return results_map


def _caption_with_gemini(image_path: Path, model_name: str, yolo_hint: list[DetectedObject]) -> dict[str, Any] | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        hint_txt = json.dumps([o.model_dump() for o in yolo_hint]) if yolo_hint else "none"
        prompt = (
            "Analyze this aerial drone surveillance frame. Return strict JSON with keys: "
            "description (1 crisp factual sentence describing visible scene, vehicles, people, structures), "
            "zone_hint (one of: main_gate, garage, perimeter_fence, warehouse_restricted, dock_pad), "
            "objects (array of {object_type, color, count}). "
            f"Optional YOLO hints: {hint_txt}"
        )
        resp = client.models.generate_content(
            model=model_name,
            contents=[
                types.Part.from_bytes(data=image_path.read_bytes(), mime_type="image/jpeg"),
                prompt,
            ],
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        parsed = json.loads(resp.text or "{}")
        return parsed if isinstance(parsed, dict) else None
    except Exception as exc:
        print(f"[warn] Gemini caption failed for {image_path.name}: {exc}")
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract aerial keyframes for AeroSentinel Mode B.")
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--out-json", required=True, type=Path)
    parser.add_argument("--out-frames", required=True, type=Path)
    parser.add_argument("--session-id", default="aerial-sample-1")
    parser.add_argument("--session-name", default="Aerial Patrol Video (sample-1.mp4)")
    parser.add_argument("--interval-sec", type=float, default=2.5)
    parser.add_argument("--max-frames", type=int, default=12)
    parser.add_argument("--max-width", type=int, default=800)
    parser.add_argument("--use-yolo", action="store_true")
    parser.add_argument("--yolo-weights", default="yolov8n.pt")
    parser.add_argument("--gemini-model", default="gemini-2.5-flash")
    parser.add_argument("--skip-existing-json", action="store_true")
    args = parser.parse_args()

    if args.interval_sec <= 0:
        raise ValueError(f"--interval-sec must be > 0, got {args.interval_sec}")
    if args.max_frames <= 0:
        raise ValueError(f"--max-frames must be > 0, got {args.max_frames}")
    if not args.video.exists():
        raise FileNotFoundError(f"Video not found: {args.video}")

    # Extract into a staging directory so existing keyframes aren't wiped on failure
    args.out_frames.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as staging_str:
        staging_dir = Path(staging_str)
        try:
            import cv2  # noqa: F401
            print("[info] Extracting keyframes with OpenCV...")
            staged = _extract_with_cv2(
                args.video, staging_dir, args.interval_sec, args.max_frames, args.max_width
            )
        except ImportError:
            print("[info] OpenCV not installed; extracting keyframes with ffmpeg...")
            staged = _extract_with_ffmpeg(
                args.video, staging_dir, args.interval_sec, args.max_frames, args.max_width
            )
        if not staged:
            raise RuntimeError(f"No keyframes extracted from {args.video}")
        if not (args.skip_existing_json and args.out_json.exists()):
            for old in args.out_frames.glob("av_*.jpg"):
                old.unlink()
        extracted: list[tuple[float, Path]] = []
        for video_sec, tmp_jpg in staged:
            dest = args.out_frames / tmp_jpg.name
            shutil.copy2(tmp_jpg, dest)
            extracted.append((video_sec, dest))

    print(f"[info] Extracted {len(extracted)} keyframes into {args.out_frames}")

    yolo_map = _run_optional_yolo(extracted, args.yolo_weights) if args.use_yolo else {}

    start_ts = datetime(2026, 12, 26, 11, 0, 0)
    telemetry_ticks = generate_patrol_telemetry(
        start_ts=start_ts,
        count=len(extracted),
        interval_sec=args.interval_sec,
        base_altitude_m=36.0,
        start_battery_pct=91.0,
        battery_drain_per_tick=0.4,
        seed=101,
    )

    frame_entries: list[dict[str, Any]] = []
    for i, (video_sec, jpg_path) in enumerate(extracted):
        frame_id = f"AV{i + 1:02d}"
        ts = start_ts + timedelta(seconds=video_sec)
        yolo_objs = yolo_map.get(jpg_path, [])
        vlm = _caption_with_gemini(jpg_path, args.gemini_model, yolo_objs)

        if vlm and vlm.get("description"):
            description = vlm["description"]
            zone_hint = vlm.get("zone_hint", "perimeter_fence")
            raw_objs = vlm.get("objects")
            objs = yolo_objs or (
                [
                    DetectedObject(
                        object_type=str(o.get("object_type", "object")),
                        color=o.get("color"),
                        count=max(1, int(o.get("count", 1))),
                        confidence=0.85,
                    )
                    for o in raw_objs
                    if isinstance(o, dict)
                ]
                if isinstance(raw_objs, list)
                else []
            )
        else:
            description = f"Aerial drone keyframe captured at t={video_sec:.1f}s from {args.video.name}."
            zone_hint = "perimeter_fence"
            objs = yolo_objs

        # Validate strictly against Pydantic models
        fi = FrameInput(
            frame_id=frame_id,
            session_id=args.session_id,
            timestamp=ts,
            source="video_frame",
            description=description,
            image_url=f"/aerial_frames/{jpg_path.name}",
            zone_hint=zone_hint,
            detected_objects_hint=objs,
        )
        tel: TelemetryPacket = telemetry_ticks[i]
        tel = tel.model_copy(update={"timestamp": fi.timestamp})

        frame_entries.append(
            {
                **fi.model_dump(mode="json"),
                "video_timestamp_sec": video_sec,
                "telemetry": tel.model_dump(mode="json"),
            }
        )

    payload = {
        "session": {
            "id": args.session_id,
            "name": args.session_name,
            "mode": "aerial_video",
            "source_attribution": "Sample aerial clip from FlytBase flytbase-ahc-swe-qa-hackathon (video/samples/sample-1.mp4); synthetic patrol telemetry paired for demo alignment.",
            "interval_sec": args.interval_sec,
        },
        "frames": frame_entries,
    }

    if not (args.skip_existing_json and args.out_json.exists()):
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"[info] Wrote {args.out_json} ({len(frame_entries)} frames)")

    total_bytes = sum(p.stat().st_size for p in args.out_frames.glob("av_*.jpg"))
    print(f"[info] Total JPEG size: {total_bytes / 1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
