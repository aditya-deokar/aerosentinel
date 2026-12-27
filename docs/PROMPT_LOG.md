# AeroSentinel — AI Prompt & Engineering Iteration Log

> Tracks key prompts, pre-prompt thinking, design trade-offs, and bug fixes throughout the build. Directly supports the **20% process walkthrough** in the final video and the **AI tool usage** section in the technical report.

---

## Entry #01 — Phase 00: Problem Framing & Project Scaffold
- **Timestamp:** 2026-12-26 23:54 IST
- **Thinking before prompting:**
  - FlytBase explicitly grades *how we direct AI, reason about scalability, experiment, and validate* — and they do **not** review raw code line by line.
  - After surveying 6 open-source drone/security repos locally, I intentionally rejected heavy enterprise infra (Kafka, MinIO, ZenML, Java KLV jars, self-hosted 32B Ollama, Cesium/MediaMTX) for the 48-hour prototype and kept them for the production scale roadmap instead.
  - Core product thesis: **deterministic security rules** for reliable alert triggers + **LangGraph cross-frame memory & LLM** for interpretation, entity resolution, recommendations, summary, and cited Q&A.
  - To ensure cloud deploys never break under rate limits or zero-key testing, `LLM_MODE=hybrid` uses Gemini Flash with automatic deterministic fallback.
- **Prompt given:**
  > *"We are building AeroSentinel, a Drone Security Analyst Agent in a clean repo at ./aerosentinel. Read ./docs/FEATURE_SPEC.md and ./docs/ARCHITECTURE.md first. Scaffold backend/app/config.py using pydantic-settings with safe defaults (SQLite, LLM_MODE=hybrid, alert thresholds for after-hours, loitering dwell, path linearity, and cooldown), plus .env.example and .gitignore. Do not add auth, Kafka, Docker Compose infra, or frontend code yet."*
- **Key refinements / rejections:**
  - Excluded `torch`, `ultralytics`, and `opencv` from runtime `backend/requirements.txt` so cloud deployments stay tiny; isolated CV dependencies for Phase 03 offline video extraction.
  - Normalized `CORS_ORIGINS` parsing to strip trailing slashes (avoids silent CORS mismatch on Vercel origins).

---

## Entry #02 — Phase 01: Schemas, SQLite WAL + FTS5 & Hybrid RRF Index
- **Timestamp:** 2026-12-27 00:05 IST
- **Thinking before prompting:**
  - Wanted one clean domain schema aligned with FlytBase's telemetry vocabulary (`flytbase-ahc-swe-qa-hackathon/protocol/src/index.ts`), plus normalized `0–1` ground-plane `foot_point_norm` from `hawkeye-lite`.
  - Enabled all three search modes (`keyword`, `vector`, `hybrid` with Reciprocal Rank Fusion `k=60`) right inside `db.py` so Phase 09 retrieval experiments and the Frame Explorer toggle reuse the exact same production code path.
  - Guarded against two subtle bugs upfront: (1) dimension mismatch if stored frames used fallback 128-dim vectors while queries use Gemini embeddings, and (2) salted Python `hash()` changing vectors across restarts (used `BLAKE2b` instead).
- **Prompt given:**
  > *"Implement Phase 01 inside aerosentinel/backend/app/: schemas.py, embeddings.py (Gemini + deterministic synonym-hash fallback), and db.py (SQLite WAL + FTS5 + Hybrid RRF k=60 search)."*
- **Verification:** Passed inline test covering all 3 search modes (`truck` / `pickup truck`), FTS5 punctuation safety (`what's near the gate?!`), time/zone/`alerts_only` filters, and cross-session `reset_session()` isolation.

---

## Entry #03 — Phase 02: Property Zones, 24h Demo Dataset & Patrol Simulator
- **Timestamp:** 2026-12-27 00:12 IST
- **Thinking before prompting:**
  - Designed the 30-frame `demo_session.json` story to deliberately exercise **every** evaluation criterion: zero false alarms (gardener straight path + daytime delivery), cross-frame entity memory (Blue Ford F150 Visit #1 at 09:00–12:02 and Visit #2 at 16:40–16:45), unattended backpack, crowd of 5, restricted warehouse breach, midnight pacing/loitering across 4 frames (`F25–F28` placed on **Day + 1** `2026-12-27T00:01–00:05`), intentional `F29` telemetry dropout, and `F30` low battery `18%`.
  - Kept `ground_truth` separated in `load_demo_session()` so runtime pipeline code never leaks benchmark labels.
  - Adapted waypoint loop interpolation from `UAV-Dashboard/backend/simulator.js` using seeded `random.Random(42)` for reproducible runs (matching `flytbase-ahc-swe-qa-hackathon`'s determinism rule).
- **Prompt given:**
  > *"Implement Phase 02: property_zones.json (5 normalized 0-1 zones + SVG map_rects + geo centers), demo_session.json (30 chronological frames F01-F30 with separate ground_truth, F29 gap, F30 18% battery), and simulator.py (seeded patrol generator + 4 live injectable scenarios)."*
- **Verification:** Validated all 5 zones (`0 <= x,y <= 1`), all 30 frames strictly chronological (`29` telemetry packets with intentional `F29` gap), deterministic waypoint generation, and all 4 injection builders.

---

## Entry #04 — Phase 03: Real Aerial Video Keyframes (`sample-1.mp4`, Mode B)
- **Timestamp:** 2026-12-27 00:15 IST
- **Thinking before prompting:**
  - Rather than shipping heavy PyTorch/OpenCV inside the cloud container (which risks OOM on 512 MB free tiers), built an offline extraction CLI (`backend/scripts/extract_aerial_video.py`) supporting OpenCV OR `ffmpeg`, optional `--use-yolo` (ByteTrack + normalized `foot_point_norm` from `hawkeye-lite`), and optional Gemini Flash Vision captioning.
  - Because `GEMINI_API_KEY` and `ultralytics` were not set in the local environment during extraction, I extracted 12 real keyframes from FlytBase's `sample-1.mp4` (`1280x720`, 25 fps, 30 s) using `ffmpeg`, **visually inspected all 12 frames**, and annotated `aerial_precomputed.json` directly from the actual pixels (zero fabricated scenes!).
- **Insight for report:**
  - Real `sample-1.mp4` footage descends from ~42 m above a campus baseball complex & multi-lane road down to ~1.2 m hovering over a perimeter drainage creek alongside a chain-link fence. Pairing a matching descending altitude curve (`42 m -> 1.2 m`) keeps telemetry realistic.
  - Key insight vs. naive YOLO-only: visual context catches semantic scene details (*"intact chain-link perimeter fence"*, *"paved footpath clear"*, *"stadium complex"*, *"dark sedan vs white sedan"*) that COCO class labels alone miss.
- **Verification:** All 12 JPEGs total `545.9 KB` (`< 2 MB`), all 12 entries validate strictly against `FrameInput` + `TelemetryPacket`, and no `.mp4`/`.pt` weights were committed.

---

## Entry #05 — Phase 04: Telemetry Fusion & Path Linearity Kinematics
- **Timestamp:** 2026-12-27 00:17 IST
- **Thinking before prompting:**
  - Adapted the nearest-timestamp telemetry join from `evISR_Intelligence/fusion_context/fusion.py` and the Haversine + linearity concepts from `semantic_fusion.py`, plus `hawkeye-lite`'s normalized `[0, 1]` ground-plane polygon check — implemented with pure Python ray-casting so the cloud container never needs OpenCV.
  - **Key bug/design catch from reading the reference repo:** `evISR_Intelligence/fusion_context/semantic_fusion.py` returns `1.0` when `total_dist == 0` (stationary). For security loitering detection that is *backwards* — a motionless person standing still at the gate at midnight IS suspicious! Changed `total_dist == 0` to return `0.0` (with `len >= 2`).
- **Verification:**
  - Gardener (`F04–F06`): `linearity = 1.0`
  - Midnight intruder (`F25–F28`): `linearity = 0.0977`, `dwell = 240.0s`
  - `F23` restricted breach: `in_restricted_zone=True, after_hours=True`
  - `F29` telemetry gap: `telemetry_stale=True` with last-known fallback (no crash)

---

## Entry #06 — Phase 05: Deterministic Rules Engine & Event-Time Alert Manager
- **Timestamp:** 2026-12-27 00:20 IST
- **Thinking before prompting:**
  - Kept `rules.py` 100% pure (zero DB, HTTP, or LLM imports) following `ai-vision-security/event_detection/`, so known safety threats always fire deterministically without LLM hallucination.
  - Upgraded `SentinelCV`'s cooldown `AlertManager` in two ways: (1) measured cooldown using **`frame.timestamp` (event time)** instead of wall-clock `time.time()` so fast 24h replay never collapses daytime and midnight alerts; (2) **merged duplicate frames into `evidence_frame_ids[]`** and supported severity escalation instead of discarding follow-up proof frames.
- **Verification:**
  - Gardener straight walk (`F04–F06`): `0` alerts
  - Midnight intruder (`F25–F28`): 1 deduplicated `after_hours_person` (`['F25','F26','F27','F28']`, `CRITICAL`) + 1 deduplicated `loitering` (`['F27','F28']`, `CRITICAL`)
  - Low battery (`18%`): `HIGH` in flight, `0` alerts when charging on dock

---

## Entry #07 — Phase 06: 5-Node LangGraph Pipeline & Cross-Frame Memory
- **Timestamp:** 2026-12-27 00:24 IST
- **Thinking before prompting:**
  - Modeled the 5-node LangGraph `StateGraph` (`observe -> fuse -> memory -> security_analyst -> persist_and_alert`) after `evISR_Intelligence/agents/swarm_graph.py` with typed `AnalysisState`.
  - Only invoke LLM alert enrichment when a deterministic rule actually fires — avoids wasting ~75% of LLM calls on quiet patrol frames.
  - Added negation stripping in the deterministic fallback extractor so phrases like *"no people or vehicles"* never create phantom detections.
- **Two real bugs caught during end-to-end verification:**
  1. **Visit-count false increment on exit:** Naive `gap > 30 min` counted `F12` (`12:00`, Blue Ford F150 *leaving* after being parked since `09:06`) as Visit #2, making `F16` (`16:40` return) Visit #3! Fixed by checking `activity not in ("exiting", "parked")` before incrementing `visit_count`.
  2. **Display name omission:** `_build_display_name()` printed `"Unattended Black at garage"` when `color="black"` and `make_model=None`. Fixed to always include `object_type` (`"Black Backpack"`).
- **Verification:**
  - `blue_ford_f150`: `visit_count == 2`, frames `['F07', 'F08', 'F09', 'F12', 'F13', 'F16', 'F17', 'F18']`
  - Normal frames `F01–F06`, `F10–F13`, `F21–F22`: `0` alerts
  - All 10 expected deduplicated alerts produced across `demo-24h` (4 `CRITICAL`, 1 `HIGH`, 5 `MEDIUM`)
  - Real aerial video session (`aerial-sample-1`): 12 frames, 4 entities, `0` false alerts

---

## Entry #08 — Phase 07: Session Summarizer & Grounded Tool-Calling Q&A
- **Timestamp:** 2026-12-27 00:28 IST
- **Thinking before prompting:**
  - Rather than dumping all 30 raw frames into Q&A/summary prompts (doesn't scale to 10,000+ frames), built 4 read-only retrieval tools (`search_frames`, `get_entity_history`, `list_alerts`, `get_session_stats`) and a compact `build_session_digest()` reused later in Phase 09 Experiment 3.
  - Added strict citation validation (`extract_valid_citations`) intersecting regex-parsed frame IDs against actually retrieved evidence so the UI never displays fabricated `[Frame Fxx]` badges.
  - **Small quality catch during verification:** For `"What objects were in the video?"`, the initial fallback cited `F01–F03` (empty sky frames!). Filtered example citations to frames with `len(objects) > 0`.
- **Verification:** Both `demo-24h` and `aerial-sample-1` produce crisp 1-sentence summaries + 3 operational bullets; all 6 golden Q&A questions passed including honest refusal on `"red helicopter"` (`cited_frame_ids=[]`).

---

## Entry #09 — Phase 08: FastAPI REST, WebSocket Live Stream & Replay Controller
- **Timestamp:** 2026-12-27 00:31 IST
- **Thinking before prompting:**
  - Wrapped app construction in `create_app(database, cfg, auto_seed)` so Phase 10 `TestClient` tests can spin up isolated temp DBs cleanly without global state leakage.
  - Pre-seeded both `demo-24h` (30 frames, 10 deduplicated alerts) and `aerial-sample-1` (12 real keyframes from `sample-1.mp4`) idempotently on lifespan boot in `< 2s` using deterministic fallback — guarantees free cloud restarts never land reviewers on an empty screen!
  - Added `POST /api/sessions/{id}/inject` with monotonic `seq_offset` (`INJ01A–C`, `INJ02A–C`) and live `/ws/live` event broadcasting.
- **Verification:** Verified `/api/health`, `/api/zones`, `/api/sessions`, `/summary`, `/frames?q=truck&mode=hybrid`, `/frames/F25`, `/analytics`, `/ask`, `/ack`, `/inject` (`midnight_intruder`), `/replay` (`step`), `404`/`422` validation, and `/ws/live` WebSocket handshake.

---

## Entry #10 — Phase 09: Reproducible A/B Benchmarks & Charts (30% Rubric)
- **Timestamp:** 2026-12-27 00:34 IST
- **Thinking before prompting:**
  - Built `backend/scripts/run_experiments.py` computing every metric strictly from real runs (zero fabricated numbers). Because no `GEMINI_API_KEY` was configured locally, Experiment 1 explicitly labels its baseline as `offline_stateless_baseline` (automatically switches to live Gemini `PURE_LLM_ALERT_PROMPT` when a key is provided).
- **Measured Results:**
  - **Exp 1 (Alerting):** Stateless single-frame baseline `70.0% P / 77.8% R / 73.7% F1` (6 FP, 4 FN) vs. AeroSentinel Rules+Memory **`100.0% P / 100.0% R / 100.0% F1`** (`5.46 ms/frame`). Selective LLM enrichment calls only `18` times (`70.0%` fewer calls vs naive `obs+alert` per frame).
  - **Exp 2 (Retrieval, 12 queries):** Keyword FTS5 `Hit@1 83.3% / Hit@3 91.7% / MRR 0.875` (paraphrased `75%`) vs. Vector `Hit@1 83.3% / Hit@3 100% / MRR 0.917` vs. **Hybrid RRF `Hit@1 91.7% / Hit@3 100% / MRR 0.944`**.
  - **Exp 3 (Context Compression):** First run caught a **real bug** — `key_alerts[:6]` truncated `abandoned_object` (alert #10 by severity), preserving only `4/5` facts at `92.7%` reduction! Widening to `key_alerts[:12]` fixed it to **`5/5` facts preserved at `90.7%` token reduction (`7,591 -> 707` tokens)**.
- **Visual polish:** Widened `exp3_context_compression.png` figure so the title never clips at the edge.

---

## Entry #11 — Phase 10: Automated Pytest Suite & Edge-Case Verification
- **Timestamp:** 2026-12-27 00:36 IST
- **Thinking before prompting:**
  - Focused on **both** happy-path and **false-positive suppression** tests (daytime gardener straight walk, whitelisted repeat vehicle, 3-person non-crowd, low battery while charging on dock).
  - Avoided the interactive `cv2.imshow` test style from `SentinelCV/tests/test_zone_engine.py` in favor of fast zero-GPU deterministic `pytest` assertions (matching `ai-vision-security/tests/test_events.py`).
- **Verification:** `27 passed in 2.88s` across 6 test modules (`test_fusion`, `test_rules`, `test_memory`, `test_alert_manager`, `test_search_and_qa`, `test_api_integration`) with zero network dependency.

---

## Entry #12 — Phase 11: Dark Ops Command Center Dashboard (Next.js)
- **Timestamp:** 2026-12-27 00:39 IST
- **Thinking before prompting:**
  - Chose a clean 2D SVG Property Tactical Map (`viewBox="0 0 640 440"`) instead of Cesium/WebRTC so the dashboard loads in milliseconds, keeps single-property awareness sharp, and deploys cleanly on free tiers.
  - Built 5 cohesive tabs (`Command Center`, `Activity Log`, `Frame Explorer` with live `Hybrid RRF / Keyword / Vector` switcher, `Analytics` with Recharts + Phase 09 measured KPI card, and `Ask Sentinel` with clickable `[Frame Fxx]` citations) plus a shared `EvidenceDrawer`, live WebSocket auto-reconnect + Sonner toasts, `+ Inject Emergency` menu, and gentle *"Waking AeroSentinel backend..."* cold-start state.
- **Security catch during build:** `npm install` flagged `next@15.2.4` with critical vulnerability `CVE-2025-66478` (which blocks Vercel deploys). Upgraded immediately to patched `next@15.5.31` and re-verified clean `npm run build`.
- **Verification:** `next build` compiled cleanly in `12.7s` with zero TypeScript or build errors (`Route / 128 kB`, `First Load JS 240 kB`). All 12 real aerial JPEG frames preserved under `frontend/public/aerial_frames/`.

---

## Entry #13 — Phase 12: Deployment Configs, WSS Safety & Smoke-Test Checklist
- **Timestamp:** 2026-12-27 00:42 IST
- **What was built:**
  - Lightweight `backend/Dockerfile` (`python:3.11-slim`, binds `${PORT:-8000}`, excludes PyTorch/OpenCV), `backend/.dockerignore`, and `backend/render.yaml` one-click blueprint (`/api/health` health check).
  - `frontend/vercel.json` and defensive `ws://` → `wss://` auto-upgrade inside `frontend/src/lib/ws.ts` to prevent mixed-content blocking on HTTPS Vercel deploys.
  - `docs/DEPLOYMENT.md` with exact Render/Railway + Vercel setup steps and full 12-item incognito smoke-test checklist.
- **Verification:** Zero tracked `.env` secrets in git, `pytest` green from `backend/`, and `next build` compiled cleanly in `4.6s`.

---

## Entry #14 — Phase 13: Technical Report, Video Script & Final Submission Package
- **Timestamp:** 2026-12-27 00:45 IST
- **What was produced:**
  - `docs/TECHNICAL_REPORT.md` — Complete 10-section report incorporating all real measured benchmarks, all 3 PNG charts, `27/27` pytest results, 7 concrete bugs caught/fixed during the build, open-source attributions, and 100+ dock scalability roadmap.
  - `docs/VIDEO_SCRIPT.md` — Minute-by-minute `6:35` voiceover walkthrough script (~80% live demo / ~20% process & first prompt).
  - `docs/SUBMISSION_CHECKLIST.md` — Final 3-link public incognito verification gate & rubric self-check.
  - Updated `README.md` with complete local commands, benchmark summary, and doc index.
- **Status:** All 14 phases (`00`–`13`) implemented, verified, committed, and pushed. Ready for final manual cloud deploy (Render + Vercel), live screenshots, PDF share, and voiceover recording!

---

## Entry #15 — Warehouse Patrol Video, Explainer Video & 3-Layer Product Upgrade
- **Timestamp:** 2026-12-27 IST
- **Thinking before implementing:**
  - Replaced the campus baseball-field `sample-1.mp4` session with a purpose-built **warehouse exterior drone security patrol** (`AV01–AV12`, `779.8 KB`, local `warehouse_security_patrol.mp4`, `1280×720`, `25 fps`, `30.24s`) so evaluators see realistic security scenarios (worker, blue F-150 Visit #1/#2, delivery van, unattended backpack, night restricted-door breach, optical zoom dwell, low-battery RTH) matching `property_zones.json`.
  - Audited the prototype honestly against the **Perception (CV) → Temporal Reasoning → Agentic Reasoning** architecture and closed 5 real gaps as native security-ops product features (zero tutorial/quiz clutter):
    1. Validated `bbox_norm`, `subtype`, `attribute_confidence` + toggleable `AnnotatedFrame` overlays (`Boxes` button).
    2. Safe `_load_local_frame_bytes()` passing real JPEG bytes to Gemini Vision when live (path-traversal guarded).
    3. Durable **`events` table** (`EventORM` + `events.py`) completing **Frame → Event → Session** 3-tier memory, `Events`/`Frames` toggle in `Activity Log`, and `detect_temporal_pattern()`.
    4. True **conditional LangGraph routing** (`evaluate_policy → enrich_and_alert | persist_only`), 4-layer `decision_trace` accordion (`Analysis Trace` inside `EvidenceDrawer`), DB-hydrated cooldowns (`AlertManager.hydrate_from_db()`), read-only `GET /api/policies` inspector, and 2 new Q&A tools (`get_event_history`, `get_zone_details`).
  - Also rendered a `02:32` annotated security-concepts & edge-case explainer video (`aerosentinel_edge_cases_explainer.mp4`, local & gitignored) covering all 8 security terms, 6 warehouse edge cases, and the `00:01 → 00:12` loitering timeline.
- **Bugs caught & fixed during real-browser Chrome QA:**
  - Objectless frame headlines duplicated full description → concise factual headlines (`FTS5` keyword MRR improved `0.875 → 0.917`).
  - `"charging box"` in `AV01` misclassified airborne drone as `charging` → fixed with negative lookahead regex.
  - Sonner toast rendered behind `EvidenceDrawer` at `bottom-right` → moved to `bottom-left` (`zIndex: 100`, `duration={4500}`).
  - `EvidenceDrawer` vertical fold tightened (`h-40` thumbnails) so `TELEMETRY SNAPSHOT` sits above the fold at `1440×900`.
  - `"What events happened today?"` truncated at `selected[:5]` → sorted anomalous-first and raised cap to `8`.
- **Verification:** `39/39` `pytest` passing (added `test_three_layers.py`), `100.0%` alerting F1, `0.944` Hybrid RRF MRR, `91.2%` digest compression (`7,781 → 682` tokens, `5/5` facts), Chrome QA `0` app console errors & `134/134` requests `200`/`304`.

---

## Entry #16 — Full Dependency Upgrade to Latest Versions & Doc Sync
- **Timestamp:** 2026-12-27 IST
- **Upgrades applied:**
  - **Backend (`backend/requirements.txt` + `.venv`):** `langchain-core` `1.9.6 → 1.9.7` (caught `google-genai 3.12.0` requiring `tenacity<9.2.0` via `pip check`, kept `tenacity 9.1.4` cleanly — `No broken requirements found.`). Current floor versions synced (`fastapi>=0.168.5`, `uvicorn>=0.58.0`, `pydantic>=2.14.4`, `sqlalchemy>=2.1.10`, `langgraph>=1.3.6`, `google-genai>=3.12.0`, `numpy>=2.5.5`, `matplotlib>=3.11.2`, `pytest>=9.2.0`).
  - **Frontend (`frontend/package.json`):** `next` `15.5.31 → 16.5.3` (Turbopack), `react`/`react-dom` `19.0 → 19.3.1`, `recharts` `2.15.4 → 3.11.3`, `lucide-react` `0.475.0 → 1.96.0`, `sonner` `2.0.1 → 2.0.8`, `tailwindcss`/`@tailwindcss/postcss` `→ 4.3.5`, `@types/node` `22 → 26.6.12`, `@types/react` `→ 19.3.4`, `typescript` `5.9.3 → 7.1.2` (`0` npm audit vulnerabilities).
- **Verification:** `tsc --noEmit` exit `0`, `next build` (Turbopack, Next `16.5.3`) exit `0`, `39/39` `pytest` passing, `pip check` clean, live REST smoke tests passing (`17` endpoints). All docs across `aerosentinel/` and `learn/` synced to the latest architecture, versions, and metrics.
