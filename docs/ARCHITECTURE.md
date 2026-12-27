# AeroSentinel — System Architecture

## 1. End-to-End 3-Layer Architecture

```mermaid
flowchart TB
    subgraph Inputs["1. Dual Input Seam"]
        A1["Mode A: 24h Patrol Simulator (demo-24h, 30 frames + telemetry)"]
        A2["Mode B: Warehouse Aerial Patrol (AV01-AV12, 779.8 KB + bbox_norm)"]
        A3["Live Event Injection (midnight intruder, breach, truck, battery)"]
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
        C1[("Tables: sessions, telemetry_packets, frames, entities, events, alerts")]
        C2[("Hybrid Search Index: FTS5 BM25 + 128-dim / Gemini Vectors (RRF k=60)")]
    end

    subgraph Agents["4. Read-Only Reporting & Tool-Using Q&A"]
        Q1["summarizer.py (compact digest -> 1-sentence brief)"]
        Q2["qa_agent.py (6 read-only tools + citation guard)"]
    end

    subgraph UI["5. Next.js 16.5.3 + React 19.3.1 Command Center (Turbopack)"]
        D1["Site Plan (2D SVG) + Live Replay / Inject + Active Policies"]
        D2["Alerts Queue + EvidenceDrawer (Boxes + Analysis Trace)"]
        D3["Activity Log (Events / Frames) + Frame Explorer (Boxes toggle)"]
        D4["Recharts 3.11 Analytics + Ask Sentinel Chat"]
    end

    A1 & A2 & A3 --> N1 --> N2 --> N3 --> N4
    N4 -- "matches > 0" --> N5A
    N4 -- "matches == 0" --> N5B
    N5A & N5B --> C1 & C2
    N5A -- "WebSocket /ws/live" --> D1 & D2
    C1 & C2 <--> Q1 & Q2
    Q1 & Q2 -- "REST" --> D1 & D4
    C1 & C2 -- "REST" --> D2 & D3 & D4
```

## 2. Core Engineering Decisions

1. **Perception → Temporal → Agentic Separation:** Pure Python handles geometry (`foot_point_norm` ray-casting), tracking math (`dwell`, `path_linearity`), event lifecycle aggregation (`events.py`), and policy evaluation (`rules.py`). Gemini handles visual/semantic extraction (with JPEG bytes when live), alert explanations, operator recommendations, summaries, and grounded Q&A — routed conditionally so quiet frames skip alert-enrichment calls (**`70.0%` fewer**).
2. **3-Tier Memory & Restart Safety:** `frames`, `events`, and `sessions` separate raw observations from multi-frame incidents and session digests. `AlertManager.hydrate_from_db()` restores active cooldown timers from SQLite on FastAPI boot so restarts never reset deduplication.
3. **Dual Input Seam & Zero-Ops Deployment:** Both `demo-24h` (synthetic ground truth) and `aerial-sample-1` (12 warehouse patrol keyframes with measured `bbox_norm`) execute through the exact same pipeline. Thin `python:3.11-slim` Docker image (zero PyTorch/OpenCV in runtime deps) boots pre-seeded in under 2 seconds and deploys seamlessly on Render/Railway + Vercel.

## 3. REST & WebSocket Surface (17 REST Endpoints + `/ws/live`)

- **Health & Config:** `GET /api/health`, `GET /api/zones`, `GET /api/policies`
- **Sessions & Briefings:** `GET /api/sessions`, `GET /api/sessions/{id}/summary`
- **3-Tier Memory & Search:** `GET /api/sessions/{id}/frames`, `GET /api/sessions/{id}/frames/{frame_id}`, `GET /api/sessions/{id}/entities`, `GET /api/sessions/{id}/events`, `GET /api/sessions/{id}/telemetry`
- **Alerts & Analytics:** `GET /api/sessions/{id}/alerts`, `POST /api/alerts/{alert_id}/ack`, `GET /api/sessions/{id}/analytics`, `GET /api/sessions/{id}/experiments`
- **Live Actions & Q&A:** `POST /api/sessions/{id}/ask`, `POST /api/sessions/{id}/inject`, `POST /api/sessions/{id}/replay`, `WS /ws/live`
