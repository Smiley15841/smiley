# Smiley AI — Remaining Work

1. **Multi-Account Google Integration Manager:**
   - Replace single-account `UNIQUE (user_id, provider)` with multi-account support (multiple Gmail, Calendar, and Google Drive accounts with independent OAuth tokens, labels, and account selection).
2. **Complete Gmail, Calendar, GitHub & WhatsApp Capabilities:**
   - Approval-gated Calendar event creation/updates/cancellation.
   - Multi-repository GitHub monitoring + commit summaries.
   - WhatsApp incoming `POST` webhook persistence and conversation history view.
3. **Approval Editing & Target Account Display:**
   - Display target account, recipient/resource, consequences, and allow editing draft payloads before approval.
4. **M6 Polish:**
   - Surface `GET /api/v1/analytics/productivity` & `POST /api/v1/analytics/schedule-optimize` in `SchedulePage.tsx`.
   - Build and test the Flutter companion app (`mobile/`) on an emulator/device.
5. **Cloud Deployment:**
   - Deploy `backend/` to Render and `frontend/` to Vercel per `docs/DEPLOYMENT.md`.
