# AeroSentinel — System Architecture

## 1. End-to-End Architecture

```mermaid
flowchart TB
    subgraph Inputs["1. Dual Input Seam"]
        A1["Mode A: Patrol Simulator<br/>(24h scenario, 30 frames + telemetry)"]
        A2["Mode B: Aerial Video Analyzer<br/>(sample-1.mp4 keyframes + optional YOLOv8/ByteTrack)"]
    end

    subgraph Pipeline["2. FastAPI + LangGraph Agent Pipeline"]
        B1["Ingestion & Telemetry Fusion<br/>Nearest-timestamp join (frame <-> GPS, alt, yaw, battery)"]
        B2["Node 1: Observation Agent<br/>Gemini Flash JSON + deterministic fallback"]
        B3["Node 2: Cross-Frame Memory Agent<br/>Entity resolution, visit counts, dwell & path linearity"]
        B4["Node 3: Hybrid Security Analyst<br/>Deterministic Rules Engine + LLM Explanation & Action"]
        B5["Node 4: Indexing & Alert Manager<br/>Embed, persist, event-time dedup, WebSocket broadcast"]
        B6["Node 5: Summary & Q&A Agent<br/>1-sentence summary + tool-calling RAG over index"]
    end

    subgraph Storage["3. Hybrid Storage Layer"]
        C1[("SQLite WAL (Postgres-ready)<br/>sessions, telemetry, frames, entities, alerts")]
        C2[("Hybrid Search Index<br/>FTS5 + Normalized Embeddings (RRF k=60)")]
    end

    subgraph UI["4. Next.js Command Center (Vercel)"]
        D1["2D SVG Property Map + Replay / Inject"]
        D2["Alerts Queue + Evidence Drawer"]
        D3["Activity Log + Frame Explorer"]
        D4["Analytics Charts + Ask Sentinel Chat"]
    end

    A1 & A2 --> B1 --> B2 --> B3 --> B4 --> B5
    B5 --> C1
    B5 --> C2
    B5 -->|"WebSocket /ws/live"| D1 & D2
    C1 & C2 <--> B6
    B6 <-->|"REST"| D3 & D4
```

## 2. Three Core Engineering Decisions

1. **Hybrid Deterministic + Agentic Alerting:** Known security thresholds (loitering dwell/linearity, after-hours window, restricted polygon breach, repeat unknown vehicles, unattended objects, crowd count, low battery) are evaluated by pure deterministic Python rules for repeatability and zero hallucination. The LLM enriches observations, correlates context, explains alerts, recommends operator actions, summarizes sessions, and answers Q&A.
2. **Dual Input Seam:** Mode A provides a deterministic 24-hour patrol replay with rich telemetry and ground truth for cloud safety and benchmarking. Mode B processes real aerial drone keyframes from `sample-1.mp4` offline so the live web demo stays lightweight without GPU dependencies.
3. **Zero-Ops Portable Deployment:** A single FastAPI backend, Next.js frontend, and SQLite WAL + FTS5 + embedding store keeps the container lean (~180 MB) and reliable on free cloud tiers, while clean repository boundaries allow swapping to PostgreSQL + `pgvector`, Kafka, MinIO, Langfuse, and TensorRT/Jetson Orin NX at fleet scale (100+ docks).
