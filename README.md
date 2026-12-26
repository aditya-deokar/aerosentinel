# AeroSentinel

**Agentic AI-powered Drone Security Analyst** — fuses simulated or real aerial drone video frames with telemetry into cross-frame entity memory, deterministic evidence-backed alerts, hybrid frame search (FTS5 + Vector RRF), one-sentence session summaries, and cited Q&A.

Built for the **FlytBase Hiring Assignment (Agentic AI Engineer)**.

---

## Architecture Highlights

- **5-Node LangGraph Pipeline:** `observe → fuse → memory → security_analyst → persist_and_alert`
- **Deterministic Rules + AI Context:** 7 pure-function security rules guarantee zero hallucinated alerts; LLM focuses on interpretation, alert explanations, recommended actions, summaries, and grounded Q&A.
- **Cross-Frame Memory & Kinematics:** Resolves returning vehicles (`Blue Ford F150`: 2 visits) and uses **path linearity** (`0.10` pacing vs `1.00` straight walk) to eliminate false-positive loitering alarms.
- **Dual Input Seam:** 30-frame 24h simulated patrol (`demo-24h`) **+** 12 real aerial keyframes extracted from `sample-1.mp4` (`aerial-sample-1`, `545.9 KB`).
- **Measured Benchmarks (`backend/scripts/run_experiments.py`):**
  - Alerting F1: **`100%`** (`0` FP, `0` FN) vs `73.7%` stateless baseline · **`70%` fewer** selective LLM calls
  - Retrieval (12 queries): Hybrid RRF **`Hit@1 91.7% / Hit@3 100% / MRR 0.944`** vs FTS5 `0.875`
  - Context compression: **`90.7%` token savings** (`7,591 → 707` tokens, `5/5` facts preserved)
- **Tests:** **`27 passed in 2.88s`** (`pytest`)

---

## Quick Start (Local)

### Backend (`http://localhost:8000`)
```powershell
cd backend
.\.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000
```

### Frontend (`http://localhost:3000`)
```powershell
cd frontend
npm install
npm run dev
```

### Run Tests & Reproducible Benchmarks
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe scripts\run_experiments.py
```

---

## Documentation

- [Technical Report](docs/TECHNICAL_REPORT.md) *(PDF/Google Doc source with charts)*
- [6:35 Voiceover Video Script](docs/VIDEO_SCRIPT.md)
- [Cloud Deployment Guide](docs/DEPLOYMENT.md)
- [Final Submission Checklist](docs/SUBMISSION_CHECKLIST.md)
- [Feature Specification](docs/FEATURE_SPEC.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [AI Prompt & Engineering Log](docs/PROMPT_LOG.md)
