# AeroSentinel — Technical Report
### FlytBase Hiring Assignment: Agentic AI Engineer

> **One-line pitch:** An always-on AI Drone Security Analyst separating **Perception (Computer Vision)**, **Temporal Reasoning (3-tier memory & event lifecycles)**, and **Agentic Reasoning (conditional LangGraph policy evaluation, auditable decision trace, and cited Q&A)**.

| Submission Link | URL *(replace before uploading PDF/Google Doc)* |
|---|---|
| **Live Deployed App** | `https://<your-vercel-app>.vercel.app` |
| **Video Walkthrough (6:40, voiceover)** | `https://<your-loom-or-youtube-link>` |
| **Report (PDF / Google Doc)** | *This document (Anyone with the link can view)* |

**At a glance:** 30-frame 24h patrol (`9` alerts, `12` events) + 12-frame warehouse patrol (`AV01–AV12`, `779.8 KB`, `6` alerts, `8` events) · Conditional 3-layer LangGraph graph · 7 deterministic policies (`GET /api/policies`) · **`100.0%` trigger F1** · **`0.944` Hybrid RRF MRR** · **`91.2%` context compression (`5/5` facts)** · **`39/39` `pytest` passing** · Next.js `16.5.3` / React `19.3.1` / LangGraph `1.3.6` (`0` npm vulns).

---

## 1. Feature Specification

### Problem
A docked autonomous drone monitors a fixed property continuously, producing video frames and flight telemetry. Property owners cannot watch hours of raw footage manually, and naive single-frame detectors have amnesia — producing duplicate alarms, missing repeat vehicles, and confusing straight-line transit with loitering.

### Value to the Property Owner
1. **Immediate situational clarity:** One-sentence shift briefing, toggleable bounding-box + ground-plane detection overlays, and aggregated **`Events`** lifecycle log (`Frames` audit toggle).
2. **High-signal alerting:** Real-time alerts backed by merged frame proof, telemetry snapshots, read-only **`Policies`** inspection, and a 4-layer **`Analysis Trace`**.
3. **Instant investigation:** Hybrid keyword + semantic frame search and 6-tool Q&A grounded strictly in recorded DB evidence.

### Three Core Requirements
- **R1 — Multi-Modal Perception & Fusion:** Validate structured detections (`object_type`, `subtype`, `color`, `make_model`, `confidence`, `attribute_confidence`, `bbox_norm`, `foot_point_norm`), pass real JPEG bytes (`Part.from_bytes`) to Gemini Vision when configured (with path-traversal protection), join nearest telemetry, handle dropped/stale packets (`> 5.0s`), and resolve geofence zones.
- **R2 — 3-Tier Memory, Conditional Routing & Evidence-Backed Alerting:** Persist **`Frame → Event → Session`** memory (durable `events` table with durations, zone transitions, `is_anomalous`, `pattern_note`), track temporary continuity IDs (`is_temporary_id: true`), route quiet frames straight to `persist_only` and matches to `enrich_and_alert`, evaluate 7 deterministic policies with DB-hydrated event-time cooldowns, and attach a structured **`decision_trace`**.
- **R3 — Searchable Frame Index, Summary & Cited Q&A:** Support time/zone/exact-object/alert filters + hybrid `FTS5` (`AND`-before-`OR`) & vector search (`RRF k=60`), produce a 1-sentence summary + 3-bullet briefing, and answer questions across **6 read-only tools** (`get_session_stats`, `get_entity_history`, `list_alerts`, `get_event_history`, `get_zone_details`, `search_frames`) with validated `[Frame]` citations.

---

## 2. Approach & 3-Layer System Architecture

```mermaid
flowchart TB
    subgraph Inputs["1. Dual Input Seam"]
        A1["Mode A: 24h Patrol Simulator (demo-24h, 30 frames + ground truth)"]
        A2["Mode B: Warehouse Aerial Patrol (AV01-AV12, 779.8 KB + bbox_norm)"]
    end

    subgraph Pipeline["2. FastAPI + Conditional 3-Layer LangGraph Pipeline"]
        N1["Node 1: observe (CV / VLM w/ JPEG bytes + Pydantic fallback)"]
        N2["Node 2: fuse (Nearest-ts telemetry join + ray-cast geofence)"]
        N3["Node 3: memory_and_events (Track IDs + Event lifecycle + patterns)"]
        N4["Node 4: evaluate_policy (7 pure rules -> conditional route)"]
        N5A["Node 5a: enrich_and_alert (Selective LLM + Trace + Dedup + WS)"]
        N5B["Node 5b: persist_only (Index frame + FTS5 + vector, 0 enrich calls)"]
    end

    subgraph Storage["3. 3-Tier Storage Layer (SQLite WAL, Postgres-ready)"]
        C1[("sessions, telemetry_packets, frames, entities, events, alerts")]
        C2[("Hybrid Search Index: FTS5 BM25 + Vectors (RRF k=60)")]
    end

    subgraph UI["4. Next.js 16.5.3 Command Center (Vercel)"]
        D1["2D SVG Site Plan + Replay / Inject + Active Policies"]
        D2["Alerts Queue + EvidenceDrawer (Boxes + Analysis Trace)"]
        D3["Activity Log (Events / Frames) + Frame Explorer (Boxes)"]
        D4["Recharts 3.11 Analytics + Ask Sentinel (6 tools)"]
    end

    A1 & A2 --> N1 --> N2 --> N3 --> N4
    N4 -- "matches > 0" --> N5A
    N4 -- "matches == 0" --> N5B
    N5A & N5B --> C1 & C2
    N5A -->|"WebSocket /ws/live"| D1 & D2
    C1 & C2 <--> D3 & D4
```

### Core Engineering Thesis: Divide Responsibilities Intelligently
- **Perception (CV / VLM):** Pydantic-validated structured detections (`bbox_norm` + `foot_point_norm`) and real image-byte Gemini Vision when live.
- **Temporal Reasoning (Python + SQLite):** Temporary tracking continuity (`entities.py`), path linearity (`straight_dist / total_path_dist` — `1.00` straight gardener vs `0.098` pacing intruder vs `0.00` stationary), and durable **`events` table** lifecycles (`events.py` + `detect_temporal_pattern()`).
- **Agentic Reasoning (Conditional LangGraph + Pure Rules + Selective LLM):** Deterministic policies (`rules.py`) guarantee zero hallucinated alarms; conditional routing sends quiet frames straight to `persist_only`; Gemini enriches alerts, summaries, and Q&A — cutting alert-enrichment calls by **`70.0%`**.

---

## 3. Assumptions, Datasets & Open-Source References

- **Simulated Dataset (`demo_session.json`):** Synthetic 24-hour docked-drone patrol (30 frames, `F01–F30`, `2026-12-26 06:00` → `2026-12-27 00:08`) with isolated `ground_truth`, intentional RF telemetry dropout (`F29`), and in-flight `18%` battery drop (`F30`).
- **Warehouse Exterior Patrol (`aerial_precomputed.json`):** 12 consistent frames (`av_001.jpg`–`av_012.jpg`, `779.8 KB` total; local `backend/app/data/warehouse_security_patrol.mp4`, `1280×720`, `25 fps`, `30.24s`). `AV01–AV09` are photorealistic scenes anchored to one fixed warehouse layout; `AV10–AV12` are optical-zoom (`1.55×`, `2.05×`) & RTH dock-pad crops of `AV09`. Pixel-frame `bbox_norm` hugs zoomed subjects while world-frame `foot_point_norm` keeps stationary coordinates accurate (`linearity = 0.0`).
- **Architectural Inspiration (studied & re-implemented cleanly in original code):** `flytbase-ahc-swe-qa-hackathon`, `evISR_Intelligence`, `hawkeye-lite`, `ai-vision-security`, `SentinelCV`, and `UAV-Dashboard`.

---

## 4. Upgraded Tech Stack & Trade-offs

| Layer | Chosen (Latest Verified) | Alternative Rejected | Why |
|---|---|---|---|
| **Backend Runtime** | FastAPI `0.168.5`, Uvicorn `0.58.0`, Pydantic `2.14.4`, SQLAlchemy `2.1.10` | Microservice swarm | Fast, typed, testable, lean `python:3.11-slim` Docker image |
| **Agent Orchestration** | Conditional **LangGraph `1.3.6`** (`langchain-core 1.9.7`) `StateGraph` | Linear script / 5 agents | Real risk-based branching (`persist_only` vs `enrich_and_alert`) with minimal overhead |
| **LLM / VLM** | **`google-genai 3.12.0`** (`gemini-2.5-flash`, `LLM_MODE=hybrid`, `tenacity 9.1.4`) | Local `qwen3-vl:32b` | Zero-GPU cloud deploys with real JPEG byte support + deterministic fallback |
| **Frame Search** | SQLite WAL + `FTS5` BM25 (`AND`-before-`OR`) + 128-dim synonym-hash / Gemini vectors (**`RRF k=60`**) | Keyword-only or vector-only | Combines exact model/time matching with paraphrased recall; Postgres+`pgvector`-ready |
| **Zone Geometry** | Pure-Python ray-casting on `[0, 1]` polygons + `foot_point_norm` | `cv2.pointPolygonTest` | Zero OpenCV runtime bloat |
| **Frontend** | **Next.js `16.5.3` (Turbopack)**, **React `19.3.1`**, **TypeScript `7.1.2`**, **Tailwind `4.3.5`**, **Recharts `3.11.3`**, **Lucide `1.96.0`**, **Sonner `2.0.8`** | Cesium 3D globe + WebRTC | Instant load, `0` npm vulnerabilities, clean single-property situational view |
| **Auth** | None | JWT login wall | Immediate evaluator access to populated Command Center |

---

## 5. Experimentation & Benchmarks *(30% Weight)*

Computed programmatically by `backend/scripts/run_experiments.py` against the labeled 30-frame `demo_session.json` ground truth (zero fabricated numbers).

### Experiment 1 — Alerting Strategy
![Experiment 1 — Alerting Strategy](charts/exp1_alerting_comparison.png)

| Strategy | Precision | Recall | F1 | FP | FN | Avg ms/frame | Enrichment Calls |
|---|---:|---:|---:|---:|---:|---:|---:|
| Stateless Single-Frame (No Memory)* | 70.0% | 77.8% | 73.7% | 6 | 4 | 0.01 | 30 |
| Rules + Memory (Fallback) | **100.0%** | **100.0%** | **100.0%** | **0** | **0** | 10.95 | 0 |
| **Hybrid (Rules + Selective LLM)** | **100.0%** | **100.0%** | **100.0%** | **0** | **0** | 10.95 *(rules only)* | **18 (`70.0%` fewer)** |

*\*When `GEMINI_API_KEY` is unset, the script explicitly labels the baseline as `offline_stateless_baseline` and automatically switches to live `PURE_LLM_ALERT_PROMPT` when a key is provided. Total pipeline calls including `observe` = `48` vs `60` naive (`20.0%` fewer overall).*

### Experiment 2 — Frame Retrieval (12 Labeled Queries)
![Experiment 2 — Frame Retrieval](charts/exp2_search_hit_at_3.png)

| Mode | Hit@1 | Hit@3 | MRR | Exact H@3 | Paraphrased H@3 | Ops H@3 |
|---|---:|---:|---:|---:|---:|---:|
| Keyword (`FTS5` BM25) | 91.7% | 91.7% | 0.917 | 100% | **75%** | 100% |
| Vector (Synonym Hash Cosine) | 83.3% | 100.0% | 0.917 | 100% | 100% | 100% |
| **Hybrid (`RRF k=60`)** | **91.7%** | **100.0%** | **0.944** | **100%** | **100%** | **100%** |

*(Removing verbatim duplicate descriptions on objectless frames improved keyword MRR from `0.875 → 0.917`; Hybrid RRF still outperforms both individual modes on MRR.)*

### Experiment 3 — Context Compression (with Real Failure Caught!)
![Experiment 3 — Context Compression](charts/exp3_context_compression.png)

- **Raw 30-frame full JSON:** `7,781` approx. tokens (`31,126` chars)
- **Compact digest v1 (`key_alerts[:6]`):** `554` approx. tokens — preserved only **`4/5` facts** *(severity sort dropped `abandoned_object`!)*
- **Compact digest v2 (`key_alerts[:12]` + event counts):** **`682` approx. tokens (`2,729` chars) — `91.2%` reduction with `5/5` facts preserved!**

---

## 6. Testing & Verification (`39/39` `pytest` + Production Build + Chrome QA)

- **Automated tests:** **`39 passed`** across 7 zero-GPU `pytest` modules (`test_fusion`, `test_rules`, `test_memory`, `test_alert_manager`, `test_search_and_qa`, `test_api_integration`, **`test_three_layers`**).
  - New coverage verifies: `bbox_norm` bounds validation, `_load_local_frame_bytes()` path-traversal guard, conditional LangGraph routing (`persist_only` vs `escalate_alert`) + 4-layer `decision_trace`, durable `events` lifecycle aggregation (`Visit #1` normal vs `Visit #2` anomalous), **`AlertManager.hydrate_from_db()` cooldown survival across simulated restarts**, `get_event_history` + `get_zone_details` Q&A tools, and `GET /api/sessions/{id}/events` + `GET /api/policies`.
- **Frontend & Dependency Verification:** `tsc --noEmit` exit `0`, **`next build` (Turbopack, Next `16.5.3`) exit `0`**, `0` npm audit vulnerabilities, `pip check` clean (`No broken requirements found.`).
- **Real-Browser Chrome QA (`1440×900` & `1280×720`):** `0` app console errors, `0` failed network requests (`200`/`304`), `0` broken images across both sessions, `Ack` persistence verified across hard reload, `Boxes` overlay toggle, `Events` vs `Frames` toggle, `Policies` inspector, `Analysis Trace` accordion, `Inject Event` toast visibility, and `5x Replay`.

---

## 7. Results Showcase

- **Executive 1-Sentence Summary (`demo-24h` — 30 frames, 9 entities, 12 events, 9 deduplicated alerts):**
  > *"Across 30 patrol frames, a Blue Ford F150 entered 2 times, while 4 critical after-hours/restricted alerts fired at main gate and warehouse restricted (battery dropped to 18% triggering RTH)."*
- **Executive 1-Sentence Summary (`aerial-sample-1` — 12 frames, 6 entities, 8 events, 6 deduplicated alerts):**
  > *"Across 12 patrol frames, a Blue Ford F150 entered 2 times, while 3 critical after-hours/restricted alerts fired at warehouse restricted (battery dropped to 18% triggering RTH)."*
- **Grounded Q&A (`aerial-sample-1`):**
  - *Q:* `"Which zones are restricted?"` → `"Monitored zones (5): Drone Dock, Main Gate, Garage & Driveway, East Perimeter, Warehouse (Restricted). Restricted geofenced zone(s): Warehouse (Restricted)."` (`get_zone_details`)
  - *Q:* `"What events happened today?"` → Returns all **8 lifecycle events anomalous-first** (`Unattended Black Backpack`, `Blue Ford F150 — Visit #2`, `Restricted-zone intrusion`, `Low battery RTH`, followed by routine daytime events) with verified `[Frame AVxx]` citations.
  - *Q:* `"Was a red helicopter seen?"` → Honest refusal (`cited_frame_ids=[]`).

---

## 8. AI Tool Usage & 12 Real Bugs Caught

Full prompt-by-prompt log tracked in `docs/PROMPT_LOG.md`. Concrete engineering catches during the build:

1. **Stationary-linearity inversion (`fusion.py`):** Flipped `total_dist == 0` from `1.0` to **`0.0`** so motionless midnight intruders trigger loitering.
2. **Exit miscounted as Visit #2 (`entities.py`):** Skipped visit increments on `exiting`/`parked` continuations (`12:00` exit stays Visit #1).
3. **Wall-clock vs. event-time cooldown (`alert_manager.py`):** Switched to `frame.timestamp` so fast replay behaves identically to real time.
4. **Cross-zone repeat-vehicle duplicate & ack reopening (`alert_manager.py`):** Set `dedup_zone = "*"` for `repeat_unknown_vehicle` and reopened `acknowledged=False` on severity escalation (`demo-24h`: `10 → 9` clean alerts).
5. **Display-name omission (`entities.py`):** Fixed `"Unattended Black"` → `"Black Backpack"`.
6. **Empty-sky Q&A citations (`qa_agent.py`):** Filtered `"What objects?"` citations to frames containing detected objects.
7. **Digest truncation (`summarizer.py`):** Caught by Experiment 3 (`4/5` facts) → widened `key_alerts[:12]` (`5/5` facts at `91.2%` reduction).
8. **Duplicate objectless headlines (`llm.py`):** Replaced verbatim description repetition with crisp factual headlines — improving FTS5 keyword MRR `0.875 → 0.917` and balancing card heights.
9. **`"charging box"` false activity (`llm.py`):** Chrome retest caught `AV01` labeled `"Drone charging"` from `"charging box"` → fixed with negative lookahead (`charging` not followed by `box/dock/pad/station`).
10. **Toast hidden behind drawer (`layout.tsx`):** Moved Sonner `<Toaster />` from `bottom-right` to `bottom-left` (`zIndex: 100`, `duration={4500}`).
11. **Anomalous events truncated in Q&A (`qa_agent.py`):** `"What events happened today?"` showed only the first `5` routine events → sorted anomalous-first and raised display cap to `8`.
12. **Dependency hygiene:** Patched `next@15.2.4` (`CVE-2025-66478`) → **`next@16.5.3`**, and caught `google-genai 3.12.0` incompatibility with `tenacity 9.2.1` via `pip check` → pinned back to `tenacity 9.1.4`.

---

## 9. Scalability Roadmap (Prototype → 100+ Docked Drones)

| Layer | 48-Hour Prototype (AeroSentinel) | Production Fleet Scale (100+ Docks) |
|---|---|---|
| **Ingest & Streaming** | JSON simulator + pre-sampled MP4 keyframes | RTSP/WebRTC via **MediaMTX** + **Kafka (KRaft)** partitioned by `dock_id` + MISB ST0601 KLV |
| **Edge CV Perception** | Offline keyframe script + live Gemini Vision bytes | **Jetson Orin NX** running YOLOv8/11 + ByteTrack/BoT-SORT via **TensorRT FP16/INT8** (~52–65 FPS) |
| **Agent Orchestration** | Single-process conditional LangGraph workflow | Stateless worker pool consuming Kafka topics; **Langfuse** tracing for cost/latency/rule drift |
| **Media & Evidence** | Static JPEGs in `public/aerial_frames/` | **MinIO / S3** encrypted clip & snapshot storage with lifecycle retention |
| **Search & Time-Series** | SQLite WAL + `FTS5` + 128-dim cosine | **PostgreSQL + `pgvector` (HNSW)** partitioned by `(org_id, date)`; **TimescaleDB** for 2 Hz telemetry |
| **Alerting & Dedup** | DB-hydrated dict + FastAPI WebSocket | **Redis** TTL dedup + pub/sub fanout + SMS/Webhook/VMS escalation + operator audit trail |
