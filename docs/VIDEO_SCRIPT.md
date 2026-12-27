# AeroSentinel — Voiceover Video Walkthrough Script (`6:40` Target)

> **Mandatory FlytBase rule:** Must be recorded **in your own voice** and run **5:00 – 8:00 minutes** (~80% live demo / ~20% process & engineering decisions).

### Pre-Recording Setup
1. **Tab 1:** Live deployed Vercel URL (warmed once so badge says green **`Live`**)
2. **Tab 2:** `docs/TECHNICAL_REPORT.md` (or exported PDF) scrolled to the **Experiments** charts
3. **Tab 3:** `docs/PROMPT_LOG.md` open at **Entry #01 (First Prompt)** + **Entry #15 (3-Layer Upgrade)**
4. **Tab 4:** Terminal showing `pytest -v` (`39 passed`)

---

## Minute-by-Minute Script

### `[0:00 – 0:40]` Opening & Problem Frame *(Demo)*
- **Show:** `Command Center` (`24h Patrol`) with `Patrol Brief` & `Briefing` expanded.
- **Say:** *"Hi, I'm Aditya. This is AeroSentinel — my Drone Security Analyst Agent built for the FlytBase hiring assignment. A docked drone streams nonstop video and telemetry that nobody can watch 24/7, and naive single-frame detectors lack memory and spam false alarms. AeroSentinel separates perception, temporal reasoning, and agentic policy evaluation — turning raw feeds into 3-tier memory, evidence-backed alerts, and cited Q&A."*

### `[0:40 – 1:45]` Layer 1 Perception: Warehouse Video & Detection Overlays *(Demo)*
- **Do:** Switch top session pill to **`Aerial Video`** → open **`Frame Explorer`** → toggle **`Boxes`** OFF and back ON over `AV02–AV11`.
- **Say:** *"Here's our warehouse exterior drone patrol — 12 consistent frames from morning baseline through a worker, a blue Ford F150 visiting twice, a delivery van, an unattended black backpack, a nighttime restricted-door breach, optical zooms, and a low-battery return to the dock pad. Every object carries Pydantic-validated detections: class, subtype, confidence, bounding box, and ground-plane footpoint. Notice on zoomed frames `AV09` through `AV11`, the pixel box hugs the zoomed suspect while world-frame `foot_point` prevents gimbal zoom from faking movement."*

### `[1:45 – 2:45]` Layer 2 Temporal Reasoning: `Events` vs `Frames` *(Demo)*
- **Do:** Switch to **`Activity Log`** on `24h Patrol` (default **`Events`** view), show **`Blue Ford F150 — Visit #1 (3h 2m)`** vs **`Visit #2 (Repeat)`**, then click **`Frames`**.
- **Say:** *"Instead of repeating 'blue truck spotted' eight times, AeroSentinel runs 3-tier memory: Frames, durable Events, and Session digests. On the default Events view, the truck collapses into Visit #1 across 3 hours and 2 minutes — exit NOT double-counted — and Visit #2 flagged anomalous after a 4-hour gap. The gardener stays 'Normal' with linearity 1.00. Flipping to Frames gives the raw 30-frame audit trail."*

### `[2:45 – 3:50]` Layer 3 Agentic Reasoning: `Policies`, `Analysis Trace` & Live Inject *(Demo)*
- **Do:** Back on **`Command Center`** → click **`Policies`** inside `Alerts Queue` → collapse it → click **`CRITICAL` `restricted_zone_breach`** (on `Aerial Video`) → expand **`Analysis Trace`** → then inject **`Midnight Intruder`** on `24h Patrol` showing bottom-left toast + auto-opened drawer.
- **Say:** *"LLMs shouldn't invent security alarms. Clicking Policies exposes all 7 deterministic thresholds. Inside LangGraph, a conditional edge routes quiet frames straight to `persist_only` — cutting enrichment LLM calls by 70% — and only matches to `enrich_and_alert`. Every alert stores a 4-layer Analysis Trace: Perception, Temporal, Policy, and Action, plus DB-hydrated cooldowns so restarts don't lose dedup state. Injecting a Midnight Intruder streams 3 pacing frames live over WebSocket into one deduplicated incident."*

### `[3:50 – 4:40]` Hybrid Search & 6-Tool Grounded Q&A *(Demo)*
- **Do:** In **`Frame Explorer`**, search `"pickup truck visits"` comparing **`Keyword`** vs **`Hybrid RRF`**. Then open **`Ask Sentinel`**:
  1. *"Which zones are restricted?"* (`get_zone_details`)
  2. *"What events happened today?"* (`get_event_history`, anomalous-first!)
  3. *"Was a red helicopter seen?"* (honest refusal, `0` citations)
- **Say:** *"Ask Sentinel routes across 6 read-only tools over frames, entities, events, zones, alerts, and stats, validating every Frame citation against DB evidence and honestly refusing things never seen."*

### `[4:40 – 5:30]` Benchmarks, Stack & Scale *(Demo)*
- **Do:** Flash **`Analytics`** tab (`Reference benchmark · demo_session.json` on Aerial Video), then Tab 2 charts, then `39 passed` terminal.
- **Say:** *"Three reproducible benchmarks back every decision: 100% alerting F1 with 0 false positives and 70% fewer enrichment calls; Hybrid RRF MRR 0.944 vs 0.917 keyword; and 91.2% digest token reduction preserving all 5 key facts. All 39 pytest checks pass on our upgraded stack — FastAPI 0.168, LangGraph 1.3.6, Next.js 16.5.3, React 19.3, Recharts 3.11, and TypeScript 7.1 — with a concrete path to 100+ docks via MediaMTX, Jetson TensorRT, Kafka, Postgres pgvector, Redis, and Langfuse."*

### `[5:30 – 6:40]` Engineering Process & Bugs Caught *(20% Process!)*
- **Do:** Show `docs/PROMPT_LOG.md` Entry #01 and Entry #15.
- **Say:** *"Before writing my first prompt, I audited 6 open-source drone repos and deliberately rejected heavy infra like Kafka and 32B local Ollama for a 48-hour deployable prototype. Along the way, I caught real bugs: inverting stationary linearity from 1.0 to 0.0, preventing parked exits from double-counting Visit #2, switching cooldowns from wall clock to event time, fixing 'charging box' false-matching drone charging on AV01, catching severity truncation in Experiment 3, and fixing event truncation in Q&A so critical incidents always lead. Thanks for watching!"*
