# Smiley AI — Setup & Testing Guide

## 1. Start the Backend (Windows PowerShell)

```powershell
cd C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
Verify: open `http://127.0.0.1:8000/` or `http://127.0.0.1:8000/docs`.

## 2. Start the Frontend (Windows PowerShell)

```powershell
cd C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley\frontend
npm run dev
```
Open `http://localhost:5173` and sign in with your Supabase account.

## 3. Connect External Accounts

- **Gemini AI (Free Tier):** Already configured in `backend/.env` (`AI_PROVIDER=gemini`).
- **Google (Gmail & Calendar):**
  1. Ensure `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are set in `backend/.env` and redirect URI `http://localhost:8000/api/v1/integrations/google/callback` is registered in Google Cloud Console.
  2. In Smiley **Settings → Google Account**, click **Connect Google** and approve permissions.
- **GitHub:** Public repositories work immediately in **Settings → GitHub Project Monitor**. For private repos, add `GITHUB_TOKEN` to `backend/.env`.
- **WhatsApp Business Cloud API:** Add `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, and `WHATSAPP_VERIFY_TOKEN` to `backend/.env`.

## 4. Test Key Workflows

- **Natural-Language Command Centre:** On **Overview**, type *"Summarise my ongoing projects and open tasks"* and click **Run**.
- **Voice Assistant:** Click the **Microphone** icon on **Overview**, speak a command, review the transcription, and click **Run**. Toggle **Voice replies on** to hear responses spoken aloud.
- **Approvals:** Draft an email reply in **Communications**, then review and click **Approve** → **Execute approved send** in **Approvals**.
- **Windows Desktop Agent:** Follow [desktop_agent/README.md](file:///C:/Users/SKYLAND/.gemini/antigravity/scratch/smiley/desktop_agent/README.md) to pair and run `agent.py`.
