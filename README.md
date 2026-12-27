# AeroSentinel

**Agentic AI-powered Drone Security Analyst** — fuses simulated or aerial warehouse drone video frames with telemetry into **3-tier memory (`Frame → Event → Session`)**, toggleable **detection box + ground-plane overlays**, a **conditional LangGraph pipeline**, deterministic evidence-backed alerts with auditable **`Analysis Trace`**, hybrid frame search (`FTS5` + Vector RRF), one-sentence session summaries, and grounded cited Q&A.

Built for the **FlytBase Hiring Assignment (Agentic AI Engineer)**.

---

## Architecture Highlights

- **Conditional 3-Layer LangGraph Pipeline:** `observe (CV/VLM w/ image bytes) → fuse (telemetry + geofence) → memory_and_events (track + lifecycle) → evaluate_policy ──(conditional)──> enrich_and_alert | persist_only`
- **3-Tier Memory (`Frame → Event → Session`):** Durable `events` table aggregates multi-frame visits/incidents with stay durations and temporal pattern notes (`Blue Ford F150`: Visit #1 `3h 2m`, Visit #2 repeat).
- **Perception Overlays & Safety:** Validated `bbox_norm` + world-frame `foot_point_norm` overlays (`Boxes` toggle), live Gemini Vision JPEG support with path-traversal guard, and explicit `(temp track ID)` honesty.
- **Deterministic Rules + Auditable Trace:** 7 pure-function policies (`GET /api/policies`, read-only UI inspector), DB-hydrated event-time cooldowns surviving restarts, and 4-layer `decision_trace` (`Perception · Temporal · Policy · Action`) inside `EvidenceDrawer`.
- **Dual Input Seam:** 30-frame 24h simulated patrol (`demo-24h`, `9` deduplicated alerts, `12` lifecycle events) **+** 12-keyframe warehouse exterior patrol (`aerial-sample-1`, `AV01–AV12`, `779.8 KB`, `6` deduplicated alerts, `8` lifecycle events; local `warehouse_security_patrol.mp4`, `1280×720`, `25 fps`, `30.24s`).
- **Latest Verified Stack:**
  - **Backend:** FastAPI `0.168.5`, Uvicorn `0.58.0`, Pydantic `2.14.4`, SQLAlchemy `2.1.10`, LangGraph `1.3.6`, LangChain Core `1.9.7`, `google-genai` `3.12.0` (`tenacity 9.1.4` constraint), NumPy `2.5.5`, Matplotlib `3.11.2`, Pytest `9.2.0`
  - **Frontend:** Next.js `16.5.3` (Turbopack), React `19.3.1`, TypeScript `7.1.2`, Tailwind CSS `4.3.5`, Recharts `3.11.3`, Lucide React `1.96.0`, Sonner `2.0.8` (`0` npm audit vulnerabilities)
- **Measured Benchmarks (`backend/scripts/run_experiments.py`):**
  - Alerting F1: **`100.0%`** (`0` FP, `0` FN) vs `73.7%` offline stateless baseline · **`70.0%` fewer** enrichment calls (`18` vs `60` naive `obs+alert`)
  - Retrieval (12 queries): Hybrid RRF **`Hit@1 91.7% / Hit@3 100% / MRR 0.944`** vs FTS5 `0.917` vs Vector `0.917`
  - Context compression: **`91.2%` token savings** (`7,781 → 682` approx. tokens, **`5/5` facts preserved**)
- **Automated Tests:** **`39 passed`** across 7 `pytest` modules (incl. `test_three_layers.py`)

---

## Quick Start (Local)

### Backend (`http://127.0.0.1:8000`)
```powershell
cd backend
.\.venv\Scripts\activate
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend (`http://localhost:3000`)
```powershell
cd frontend
npm install
npm run dev
```

### Run Tests, Build & Reproducible Benchmarks
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe scripts\run_experiments.py

cd ..\frontend
npm run lint
npm run build
```

---

## Documentation

- [Technical Report](docs/TECHNICAL_REPORT.md) *(PDF/Google Doc source with charts)*
- [Voiceover Video Script](docs/VIDEO_SCRIPT.md)
- [Cloud Deployment Guide](docs/DEPLOYMENT.md)
- [Final Submission Checklist](docs/SUBMISSION_CHECKLIST.md)
- [Feature Specification](docs/FEATURE_SPEC.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [AI Prompt & Engineering Log](docs/PROMPT_LOG.md)
