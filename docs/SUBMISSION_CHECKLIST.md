# AeroSentinel — Final Submission Checklist

Complete these final manual steps and verify **all 3 links in a fresh Incognito browser window** before submitting to the FlytBase portal:

## 1. Deploy Live App (5 min)
- [ ] Deploy `aerosentinel/backend` on Render/Railway (`backend/Dockerfile`, see `docs/DEPLOYMENT.md`)
- [ ] Deploy `aerosentinel/frontend` on Vercel (`root=frontend`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL=wss://...`)
- [ ] Confirm `CORS_ORIGINS` on backend matches your exact Vercel URL (no trailing slash!)
- [ ] Open Vercel link in **Incognito**: `Live` green dot, populated summary, real aerial thumbnails, live `Inject Emergency`, cited Q&A

## 2. Export & Share Technical Report
- [ ] Open `docs/TECHNICAL_REPORT.md`, replace the 2 URL placeholders at the top
- [ ] Paste into Google Docs (or export PDF with the 3 PNG charts from `docs/charts/` + 4 live app screenshots + `pytest` screenshot)
- [ ] Upload to Google Drive → Share → **Anyone with the link can view**
- [ ] Test Drive link in **Incognito** (no *"Request access"* screen!)

## 3. Record & Share Voiceover Video
- [ ] Record using `docs/VIDEO_SCRIPT.md` (**your own voice**, `5:00 – 8:00`, target `6:35`, ~80% demo / ~20% process)
- [ ] Upload to Loom / Unlisted YouTube / Google Drive
- [ ] Test video link in **Incognito** with audio on

## 4. Portal Submission Verification
- [ ] **Link 1:** Deployed live web app URL (**NOT** a GitHub repo link!)
- [ ] **Link 2:** Public Technical Report PDF / Google Doc link
- [ ] **Link 3:** Public voiceover video link
- [ ] Keep deployed backend/frontend online throughout FlytBase's review window!

## Evaluation Rubric Self-Score

| Criterion | Weight | Key Evidence Delivered |
|---|---:|---|
| Experimentation & Innovation | **30%** | 3 real A/B benchmarks + PNG charts + hybrid rules/LLM + live injection + real aerial video mode |
| Correctness & Model Performance | 25% | 7 deterministic rules, `100%` trigger F1, 0 false positives, `evidence_frame_ids[]`, `27/27` pytest |
| Reasoning & Scalability | 25% | Cross-frame `blue_ford_f150` 2-visit memory, path linearity, RAG citations, 100+ dock scale table |
| Documentation & Process | 20% | 10-section report, `PROMPT_LOG.md` (14 entries), honest bug catches, 6:35 voiceover script |
