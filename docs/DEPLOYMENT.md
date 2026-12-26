# AeroSentinel — Cloud Deployment & Smoke-Test Guide

Deploy AeroSentinel in **~5 minutes** with zero login walls and pre-seeded demo data on cold boot.

---

## 1. Deploy Backend (Render Free Tier or Railway)

1. Go to **Render** (`https://render.com`) → **New** → **Web Service** → connect `aditya-deokar/aerosentinel`.
2. Configure:
   - **Root Directory:** `backend`
   - **Runtime:** `Docker` (uses `backend/Dockerfile`, ~180 MB image — no PyTorch/OpenCV)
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
4. Copy the live URL, e.g. `https://aerosentinel-api.onrender.com`, and verify:
   ```bash
   curl https://aerosentinel-api.onrender.com/api/health
   ```
   Expect: `{"status":"ok","sessions_count":2,...}`.

*(Alternative: Railway — point service root to `/backend`, Railway auto-detects `Dockerfile` and injects `$PORT`.)*

---

## 2. Deploy Frontend (Vercel)

1. Go to **Vercel** (`https://vercel.com`) → **Add New Project** → import `aditya-deokar/aerosentinel`.
2. Configure:
   - **Root Directory:** `frontend`
   - **Framework Preset:** Next.js (`next@15.5.31`, CVE-2025-66478 patched)
3. Set Environment Variables:
   ```env
   NEXT_PUBLIC_API_URL=https://aerosentinel-api.onrender.com
   NEXT_PUBLIC_WS_URL=wss://aerosentinel-api.onrender.com/ws/live
   ```
   *(Always use `wss://` on `https://` Vercel sites — `ws.ts` also auto-upgrades `ws://` as a safety net.)*
4. Deploy! Copy your exact Vercel production URL (`https://aerosentinel-xxxx.vercel.app`) and paste it into the backend's `CORS_ORIGINS` (no trailing slash!), then redeploy backend once if updated.

---

## 3. Keep Warm & Verify in Incognito

Free Render instances sleep after 15 min of inactivity (~25–40s cold start; the frontend displays *"Waking AeroSentinel backend..."* automatically).

Run this full checklist in a **fresh Incognito browser window**:
- [ ] Zero console errors and zero mixed-content blocks
- [ ] 1-sentence AI summary renders on load + Briefing expands to 3 bullets
- [ ] WebSocket badge shows **Live** (green)
- [ ] 2D SVG Property Map renders zones, drone marker, trail, and pulsing alert pins
- [ ] Switching to **Aerial Video (sample-1)** displays all 12 real JPEG thumbnails cleanly
- [ ] Clicking any alert opens `EvidenceDrawer` with linked frame IDs, telemetry, explanation, and recommended action
- [ ] Clicking **Acknowledge** persists after hard refresh
- [ ] `Frame Explorer` returns ranked results for `"pickup truck visits"` across `Hybrid RRF`, `Keyword`, and `Vector`
- [ ] `Ask Sentinel` answers *"How many times did the blue Ford F150 enter today?"* with clickable `Frame F07` / `Frame F16` pills
- [ ] Clicking **Inject Emergency → Midnight Intruder** triggers a live toast + new alert card
- [ ] Replay **Replay / Reset** runs cleanly
- [ ] **Analytics** charts render at 1440px and 1280px widths
