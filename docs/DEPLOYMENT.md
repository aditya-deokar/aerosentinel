# AeroSentinel — Cloud Deployment & Smoke-Test Guide

Deploy AeroSentinel in **~5 minutes** with zero login walls and pre-seeded demo data on cold boot.

---

## 1. Deploy Backend (Render Free Tier or Railway)

1. Go to **Render** (`https://render.com`) → **New** → **Web Service** → connect `aditya-deokar/aerosentinel`.
2. Configure:
   - **Root Directory:** `backend`
   - **Runtime:** `Docker` (`backend/Dockerfile`, `python:3.11-slim` — zero PyTorch/OpenCV)
   - **Health Check Path:** `/api/health`
3. Set Environment Variables:
   ```env
   APP_ENV=production
   LLM_MODE=hybrid
   GEMINI_MODEL=gemini-2.5-flash
   GEMINI_API_KEY=<optional-gemini-key>
   CORS_ORIGINS=https://<your-vercel-app>.vercel.app,http://localhost:3000
   DATABASE_URL=sqlite:///./aerosentinel.db
   ```
   *(If `GEMINI_API_KEY` is blank or rate-limited, `LLM_MODE=hybrid` falls back cleanly to deterministic extraction & grounded templates so reviewers never hit a 500 error.)*
4. Verify:
   ```bash
   curl https://aerosentinel-api.onrender.com/api/health
   curl https://aerosentinel-api.onrender.com/api/policies
   ```
   Expect: `{"status":"ok","sessions_count":2,"db":"sqlite",...}` and `7` policies.

*(Alternative: Railway — point service root to `/backend`, Railway auto-detects `Dockerfile` and injects `$PORT`.)*

---

## 2. Deploy Frontend (Vercel)

1. Go to **Vercel** (`https://vercel.com`) → **Add New Project** → import `aditya-deokar/aerosentinel`.
2. Configure:
   - **Root Directory:** `frontend`
   - **Framework Preset:** Next.js (**`next@16.5.3`**, React `19.3.1`, TypeScript `7.1.2`, **`0` npm audit vulnerabilities**)
3. Set Environment Variables:
   ```env
   NEXT_PUBLIC_API_URL=https://aerosentinel-api.onrender.com
   NEXT_PUBLIC_WS_URL=wss://aerosentinel-api.onrender.com/ws/live
   ```
   *(Always use `wss://` on `https://` Vercel sites — `ws.ts` also auto-upgrades `ws://` as a safety net.)*
4. Deploy! Copy your exact Vercel URL (`https://aerosentinel-xxxx.vercel.app`) into backend `CORS_ORIGINS` (no trailing slash!), then redeploy backend once if changed.

---

## 3. Incognito Smoke-Test Checklist

Free Render instances sleep after 15 min of inactivity (~25–40s cold start; the UI displays *"Waking AeroSentinel backend..."* automatically). Verify in a **fresh Incognito browser window**:
- [ ] Zero console errors and zero mixed-content blocks
- [ ] `Patrol Brief` renders + `Briefing` expands to 3 bullets; WebSocket badge shows **`Live`** (green)
- [ ] `Site Plan` SVG renders 5 zones, drone reticle, trail, and `9` pins (`24h Patrol`)
- [ ] `Alerts Queue` → **`Policies`** reveals all `7` deterministic thresholds (`cooldown 180s`)
- [ ] `Activity Log` defaults to **`Events`** (`12` lifecycle events on `demo-24h`) and toggles to **`Frames`** (`30`)
- [ ] `Aerial Video` displays all `12` warehouse JPEGs (`av_001.jpg`–`av_012.jpg`, `AV01 = "Clear sweep at dock pad, 07:30."`) with aligned **`Boxes`** toggle ON/OFF
- [ ] `EvidenceDrawer` renders boxed image, `(temp track ID)` note, **`Analysis Trace`** accordion (`Perception · Temporal · Policy · Action`), and `TELEMETRY SNAPSHOT` above the fold at `1440×900`
- [ ] `Ack` persists across hard refresh
- [ ] `Frame Explorer` ranks `"pickup truck visits"` across `Hybrid RRF`, `Keyword`, and `Vector`
- [ ] `Ask Sentinel` answers *"Which zones are restricted?"* (`get_zone_details`), *"What events happened today?"* (`get_event_history`, anomalous-first), and refuses *"Was a red helicopter seen?"* (`0` citations)
- [ ] `Inject Event → Midnight Intruder` shows bottom-left toast alongside auto-opened `EvidenceDrawer`; `Reset` + `5x Replay` restores cleanly
- [ ] `Analytics` renders `Reference benchmark · demo_session.json (30 frames)` on `Aerial Video` and clean Recharts 3.11 graphs at `1440px` and `1280px`
