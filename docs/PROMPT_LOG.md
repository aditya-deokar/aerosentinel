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
