# AeroSentinel — Voiceover Video Walkthrough Script (`6:35` Target)

> **Mandatory FlytBase rule:** Must be recorded **in your own voice** and run **5:00 – 8:00 minutes** (~80% live demo / ~20% process & first prompt).

### Pre-Recording Setup (Open These Tabs Ready)
1. **Tab 1:** Your live deployed Vercel URL (hard-refreshed once so Render backend is warm and badge says **`Live`**!)
2. **Tab 2:** `docs/TECHNICAL_REPORT.md` (or exported PDF) scrolled to the **Experiments** charts
3. **Tab 3:** `docs/PROMPT_LOG.md` open at **Entry #01 (First Prompt)** + Entry #07 / #10 (bugs caught)
4. **Tab 4:** Terminal showing `pytest -v` green output (`27 passed in 2.88s`)

---

## Minute-by-Minute Script

### `[0:00 – 0:35]` Opening & Problem Frame *(Demo)*
- **Show:** Live Deployed App URL in browser (`Command Center` tab).
- **Say:** *"Hi, I'm Aditya. This is AeroSentinel — my Drone Security Analyst Agent built for the FlytBase hiring assignment. A docked drone generates nonstop video and telemetry, which nobody can watch 24/7. AeroSentinel turns that stream into three things: cross-frame memory across the whole day, deterministic evidence-backed alerts, and instant searchable Q&A. You're looking at the live deployed app right now — no login wall, pre-seeded so you can explore it immediately."*

### `[0:35 – 1:45]` Command Center, Summary & Evidence Drawer *(Demo)*
- **Do:** Point at the **1-sentence AI Summary Banner**, click **Briefing** to expand the 3 bullets, hover the **2D SVG Tactical Map**, then click the **`CRITICAL` Midnight Loitering** alert to open **`EvidenceDrawer`**.
- **Say:** *"Right at the top is a one-sentence AI summary plus a 3-bullet operational briefing covering activity, threats, and drone health. On the left is our tactical property map — zones, drone position with heading cone, patrol trail, and pulsing critical pins. Notice I skipped heavy Cesium 3D globes here so it loads instantly and stays readable for a single property. When I click this midnight loitering alert at Main Gate, the Evidence Drawer opens with exact proof: why it triggered, a recommended operator action, cross-frame dwell time, all four merged frames `F25` through `F28` deduplicated into one clean alert, and the exact telemetry snapshot."*

### `[1:45 – 2:45]` Live Emergency Injection *(Demo)*
- **Do:** Close drawer, click **`Inject Emergency` → `Warehouse Breach`** (or **`Midnight Intruder`**). Show the real-time **Sonner toast**, updated **Alerts Queue**, pulsing red pin on the map, and auto-opened Evidence Drawer.
- **Say:** *"Let's prove this runs through a live LangGraph pipeline, not static JSON. I'll click Inject Emergency — Midnight Intruder. Behind the scenes FastAPI streams three pacing frames through our 5-node LangGraph graph — observe, fuse telemetry, cross-frame memory, deterministic rules, and persist/alert — pushing live updates over WebSocket right into the toast, map, and alerts queue."*

### `[2:45 – 3:40]` Frame Explorer + Real Aerial Video (`sample-1.mp4`) *(Demo)*
- **Do:** Switch to **`Frame Explorer`**. Type `"pickup truck visits"`. Toggle **`Keyword`** vs **`Hybrid RRF`** to show semantic/synonym recall. Then switch the top session pill to **`Aerial Video (sample-1)`** and click an aerial thumbnail.
- **Say:** *"Every frame is indexed in SQLite FTS5 plus normalized embeddings fused with Reciprocal Rank Fusion. If I search 'pickup truck visits', plain keyword matching misses frames that say 'Ford F150' — Hybrid RRF ranks them right at the top. And I didn't stop at simulated text: switching to Aerial Video shows 12 real keyframes extracted from FlytBase's `sample-1.mp4` drone clip, paired with descending altitude telemetry from 42 meters down to 1.2 meters — running through the exact same indexing and summary pipeline."*

### `[3:40 – 4:30]` Ask Sentinel Q&A + Hallucination Refusal *(Demo)*
- **Do:** Open **`Ask Sentinel`**. Click:
  1. *"How many times did the blue Ford F150 enter today?"* → click **`Frame F07`** pill to jump into Evidence Drawer!
  2. *"Was a red helicopter seen?"* → show honest refusal (`no recorded evidence`, zero citation pills!).
- **Say:** *"Here's Ask Sentinel, our grounded RAG agent. It has four read-only tools — search frames, entity history, list alerts, and session stats — and it validates every citation against retrieved DB rows. Ask how many times the blue Ford F150 entered, and it accurately says two distinct visits across main gate and garage, with clickable Frame pills. Ask about a red helicopter that never appeared, and it honestly reports no recorded evidence instead of hallucinating."*

### `[4:30 – 5:20]` Experiments, Testing & Fleet Scale *(Demo)*
- **Do:** Switch briefly to **`Analytics`** tab (Recharts + measured KPI card), then Tab 2 (**`TECHNICAL_REPORT.md`**) showing the 3 PNG benchmark charts, then Tab 4 (`pytest` green terminal).
- **Say:** *"On Analytics you can see events by hour, alerts by severity, object sightings, and the battery curve dipping to 18% at `F30`. In my report I ran three reproducible experiments: our hybrid rules+memory pipeline hit 100% trigger F1 with zero false positives and 70% fewer LLM calls than naive per-frame prompting; Hybrid RRF beat keyword search on MRR — 0.944 vs 0.875; and our compact session digest cut prompt tokens by 90.7% while preserving all 5 key facts. All 27 automated pytest checks pass in under 3 seconds. And the report outlines exactly how this scales to 100+ docks with Kafka, MediaMTX, TensorRT on Jetson Orin NX, MinIO, Postgres pgvector, and Langfuse."*

### `[5:20 – 6:40]` Your Process & First Prompt *(20% Process!)*
- **Do:** Switch to Tab 3 (**`docs/PROMPT_LOG.md`**) showing Entry #01, plus briefly flash `FEATURE_SPEC.md` and your IDE file tree.
- **Say:** *"Quickly on how I worked and directed AI: before writing my first prompt, I audited six open-source drone and security repos locally and deliberately rejected heavy enterprise infra like Kafka, Java KLV decoding, and a 32B local Ollama model for a 48-hour deployable prototype. My very first prompt scaffolded a lean FastAPI + LangGraph core with `LLM_MODE=hybrid` and deterministic fallback. Along the way, I caught real bugs AI-generated logic introduced: first, returning linearity 1.0 when a person stood completely still hid stationary midnight intruders — I flipped it to 0.0; second, a parked Ford F150 leaving after 3 hours was miscounted as Visit #2; third, wall-clock `time.time()` cooldowns broke fast replay — I switched to event time; and fourth, Experiment 3 caught our digest dropping the 10th alert by severity. Catching and verifying those decisions is where the real engineering happened. Thanks for watching!"*

---

### Quick Recording Checklist
- [ ] Microphone clear, quiet room, **own voice**
- [ ] Final length strictly between **5:00 and 8:00** (aim for **6:15 – 7:00**)
- [ ] Public permissions verified in Incognito (Loom / Unlisted YouTube / Google Drive)
