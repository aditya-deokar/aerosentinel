# AeroSentinel — Feature Specification

## 1. Problem Statement
A docked autonomous drone monitors a warehouse or property throughout the day, generating continuous video frames and telemetry streams (GPS position, altitude, heading, speed, battery, dock state). Property owners and security operators cannot watch hours of raw feeds continuously, and naive single-frame detectors produce noisy, uncontextualized alarms with no memory of prior visits or event lifecycles.

## 2. Value to a Property Owner
**AeroSentinel** transforms raw drone patrols into a trustworthy, auditable security analyst delivering:
- **Instant clarity:** A concise one-sentence shift briefing, structured activity log (`Events` lifecycle view + raw `Frames` audit), and toggleable detection overlays on aerial frames.
- **High-signal alerting:** Real-time alerts for genuine security and drone-health risks — each linked to merged frame proof, telemetry context, configurable policy thresholds, and a 4-layer **`Analysis Trace`**.
- **Fast investigation:** Hybrid keyword + semantic frame search, 6 read-only Q&A tools, and cited natural-language answers that refuse absent subjects.

## 3. Core Requirements

### R1 — Multi-Modal Perception & Telemetry Fusion
- Process paired video frames and drone telemetry (`lat`, `lon`, `altitude_m`, `speed_ms`, `heading_deg`, `battery_pct`, `flight_status`, `dock_status`).
- Support both **simulated 24-hour patrol replay** (`demo-24h`, 30 frames) and **generated warehouse exterior drone patrol keyframes** (`aerial-sample-1`, 12 frames `AV01–AV12`, `779.8 KB`, paired with local `warehouse_security_patrol.mp4` `1280×720`, `25 fps`, `30.24s`).
- Validate structured detections with Pydantic (`object_type`, `subtype`, `color`, `make_model`, `confidence`, `attribute_confidence`, `bbox_norm`, `foot_point_norm`).
- Pass real JPEG bytes (`types.Part.from_bytes`) to Gemini Vision when configured (with path-traversal protection); otherwise fall back cleanly to deterministic negation-safe extraction.
- Bind every frame to its nearest telemetry packet, resolve zones, gracefully flag stale telemetry (`> 5.0s`), and render toggleable bounding-box + ground-plane overlays.

### R2 — 3-Tier Temporal Memory, Conditional Routing & Evidence-Backed Alerting
- Maintain **3 explicit memory tiers:** `Frame` (`frames`), `Event` (`events` lifecycle table with durations, zone transitions, `is_anomalous`, `pattern_note`), and `Session` (`sessions` summary + digest).
- Track temporary continuity IDs (`is_temporary_id: true`) across frames to compute repeat visits (ignoring exit/parked continuations), dwell time, and path linearity.
- Route frames conditionally in LangGraph: quiet frames go straight to `persist_only`; rule matches go to `enrich_and_alert`.
- Evaluate 7 deterministic policies (`GET /api/policies`, read-only UI inspector), apply DB-hydrated event-time cooldown deduplication (survives restarts), reopen ack on severity escalation, and attach a structured **`decision_trace`** (`Perception · Temporal · Policy · Action`) to every alert.

### R3 — Searchable Frame Index, Summary & Cited Q&A
- Index every processed frame for filtering by time range, zone, exact object type, and alert status, plus **hybrid keyword (`FTS5` BM25, `AND`-before-`OR`) + semantic vector search** (Reciprocal Rank Fusion `k=60`).
- Generate a **one-sentence executive summary** and 3-bullet operational shift briefing per session.
- Answer follow-up questions across **6 read-only tools** (`get_session_stats`, `get_entity_history`, `list_alerts`, `get_event_history`, `get_zone_details`, `search_frames`) strictly from indexed DB evidence with validated `[Frame]` citations and anomalous-first event summaries.

## 4. Explicit Non-Goals (48-Hour Prototype Scope)
- No physical drone hardware control or live RTSP/WebRTC streaming servers.
- No distributed event brokers/infra (Kafka, MinIO, Redis, Kubernetes).
- No self-hosted 32B local VLMs or TensorRT/Jetson builds (documented in the production scale roadmap).
- No authentication/login walls so evaluators land directly inside the populated Command Center.
- No facial recognition or real-world personal identity inference (`is_temporary_id: true`).

## 5. Attribution & Data Assumptions
- `demo_session.json` uses synthetic timestamps, descriptions, and property coordinates with isolated `ground_truth`.
- `aerial_precomputed.json` (`aerial-sample-1`) uses 12 warehouse exterior scenes (`AV01–AV09` photorealistic scenes anchored to one warehouse layout; `AV10–AV12` optical-zoom & RTH crops of `AV09`) assembled locally into `warehouse_security_patrol.mp4`, with visually measured `bbox_norm` and paired synthetic telemetry.
- Reference patterns studied and re-implemented cleanly in original code: `evISR_Intelligence`, `hawkeye-lite`, `ai-vision-security`, `SentinelCV`, `UAV-Dashboard`, and `flytbase-ahc-swe-qa-hackathon` (original `sample-1.mp4` remains untouched outside the repo).
