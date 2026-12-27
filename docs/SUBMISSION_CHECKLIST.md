# AeroSentinel — Final Submission Checklist

Complete these final manual steps and verify **all 3 links in a fresh Incognito browser window** before submitting to the FlytBase portal:

## 1. Security & Git Hygiene
- [ ] Verify/rotate the key-like value in `.env.example` and replace it with an empty placeholder before pushing publicly
- [ ] Confirm `*.mp4`, `*.db*`, and `.env` remain excluded by `.gitignore`
- [ ] Commit & push latest upgrades (Next.js `16.5.3`, 3-layer architecture, warehouse keyframes, updated docs)

## 2. Deploy Live App (5 min)
- [ ] Deploy `aerosentinel/backend` on Render/Railway (`backend/Dockerfile`, see `docs/DEPLOYMENT.md`)
- [ ] Deploy `aerosentinel/frontend` on Vercel (`root=frontend`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL=wss://...`)
- [ ] Confirm backend `CORS_ORIGINS` matches exact Vercel URL (no trailing slash!)
- [ ] Run the 12-item Incognito smoke test in `docs/DEPLOYMENT.md`

## 3. Export & Share Technical Report
- [ ] Open `docs/TECHNICAL_REPORT.md`, replace the 2 URL placeholders at the top
- [ ] Export PDF / paste into Google Docs with the 3 PNG charts from `docs/charts/` + 4 live app screenshots (`Frame Explorer` Boxes ON, `Activity Log` Events, `EvidenceDrawer` Analysis Trace, `Policies` inspector)
- [ ] Share → **Anyone with the link can view** and test in Incognito

## 4. Record & Share Voiceover Video
- [ ] Record using `docs/VIDEO_SCRIPT.md` (**your own voice**, `5:00 – 8:00`, target `6:40`, ~80% demo / ~20% process)
- [ ] Upload to Loom / Unlisted YouTube / Google Drive and test in Incognito with audio on

## 5. Evaluation Rubric Self-Score

| Criterion | Weight | Key Evidence Delivered |
|---|---:|---|
| Experimentation & Innovation | **30%** | 3 reproducible A/B benchmarks + PNG charts + conditional LangGraph + live injection + warehouse patrol video + detection overlays |
| Correctness & Model Performance | 25% | 7 deterministic rules, `100.0%` F1, `0` FP/FN, `bbox_norm` + `foot_point_norm`, `evidence_frame_ids[]`, **`39/39` pytest** |
| Reasoning & Scalability | 25% | 3-tier memory (`Frame → Event → Session`), DB cooldown hydration, `Analysis Trace`, 6 Q&A tools + citations, 100+ dock scale table |
| Documentation & Process | 20% | Updated Technical Report, `PROMPT_LOG.md` (16 entries), real bug catches, updated `6:40` voiceover script |
