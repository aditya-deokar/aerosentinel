# AeroSentinel — Feature Specification

## 1. Problem Statement
A docked autonomous drone monitors a property throughout the day, generating continuous video frames and telemetry streams (GPS position, altitude, heading, speed, battery, dock state). Property owners and security operators cannot watch hours of raw feeds continuously, and naive single-frame detectors produce noisy, uncontextualized alarms with no memory of prior visits.

## 2. Value to a Property Owner
**AeroSentinel** transforms raw drone patrols into a concise, trustworthy security analyst that delivers:
- **Instant clarity:** What happened during the patrol in one sentence, backed by structured activity logs.
- **High-signal alerting:** Real-time alerts for genuine threats (after-hours intruders, loitering, restricted-zone breaches, repeat unknown vehicles, unattended items, crowds, drone anomalies) with supporting frame proof.
- **Fast investigation:** Searchable frame-by-frame memory and natural-language Q&A with clickable evidence citations.

## 3. Core Requirements

### R1 — Multi-Modal Ingestion & Contextual Logging
- Process paired video frames and drone telemetry (`lat`, `lon`, `altitude_m`, `heading_deg`, `speed_ms`, `battery_pct`, `flight_status`, `dock_status`).
- Support both **simulated 24-hour patrol replay** (Mode A, text descriptions + telemetry ticks) and **pre-analyzed real aerial video keyframes** (Mode B, sourced from FlytBase's public `flytbase-ahc-swe-qa-hackathon` sample clip `sample-1.mp4`).
- Bind every frame to its nearest telemetry packet, resolve the property zone, gracefully flag missing/stale telemetry, and log structured observations (`objects`, `color`, `make_model`, `activity`, `zone`, `summary_line`).

### R2 — Cross-Frame Memory & Evidence-Backed Hybrid Alerting
- Track entities across the full patrol session to recognize repeat appearances (e.g., *"Blue Ford F150 entered twice today"*), zone dwell durations, and path linearity (distinguishing pacing/loitering from straight-line transit).
- Evaluate known safety conditions with **deterministic rules** (never letting an LLM invent unchecked alarms), apply event-time cooldown deduplication, and link every alert to its exact `evidence_frame_ids[]`, telemetry snapshot, AI explanation, and recommended action.

### R3 — Searchable Frame-by-Frame Index, Summary & Cited Q&A
- Index every processed frame for filtering by time range, zone, object type, and alert status, plus **hybrid keyword (FTS5) + semantic vector search** (Reciprocal Rank Fusion).
- Generate a **one-sentence executive summary** and 3-bullet operational shift briefing per session.
- Answer follow-up questions (e.g., *"How many times did the blue Ford F150 enter today?"*, *"Was anyone near the gate at midnight?"*) strictly from indexed DB evidence with validated `[Frame Fxx]` citations.

## 4. Explicit Non-Goals (48-Hour Scope)
- No physical drone hardware control or live RTSP/WebRTC streaming servers.
- No distributed event brokers/infra (Kafka, MinIO, ZenML, Kubernetes).
- No self-hosted 32B local VLMs or TensorRT/Jetson builds (documented in the production scale roadmap instead).
- No authentication/login walls so evaluators can access the deployed prototype immediately.
- No facial recognition or personal identity inference.

## 5. Attribution & Data Assumptions
- Simulated 24-hour scenario (`demo_session.json`) uses synthetic timestamps, descriptions, and property coordinates.
- Optional real aerial video mode (`aerial_precomputed.json`) samples keyframes from FlytBase's open-source `flytbase-ahc-swe-qa-hackathon` sample pack (`sample-1.mp4`).
- Architectural patterns are studied and adapted cleanly from MIT/open-source references (`evISR_Intelligence`, `hawkeye-lite`, `ai-vision-security`, `SentinelCV`, `UAV-Dashboard`, and `flytbase-ahc-swe-qa-hackathon`), credited in the final report.
