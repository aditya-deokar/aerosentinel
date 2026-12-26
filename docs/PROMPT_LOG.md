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
