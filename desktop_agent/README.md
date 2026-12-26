# Smiley Local Windows Desktop Agent

A separate, secure local Windows agent that connects outbound to the Smiley backend to execute explicitly whitelisted browser (Playwright) and Windows UI actions.

## Setup (Windows PowerShell)

```powershell
cd C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley\desktop_agent
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\playwright.exe install chromium
```

## Pairing

1. In Smiley **Settings → Computer Control**, click **Pair Desktop Agent** to generate your `SMILEY_AGENT_ID` and one-time `SMILEY_AGENT_TOKEN`.
2. Create `desktop_agent/.env`:
   ```env
   # Deployed backend (use http://127.0.0.1:8000 only when running the backend locally)
   SMILEY_API_URL=https://smiley-ewaw.onrender.com
   SUPABASE_URL=https://your-project.supabase.co
   SUPABASE_PUBLISHABLE_KEY=your-publishable-key
   SUPABASE_EMAIL=your-account-email
   SUPABASE_PASSWORD=your-account-password
   SMILEY_AGENT_ID=your-agent-id
   SMILEY_AGENT_TOKEN=your-one-time-token
   ```
3. Run:
   ```powershell
   .\.venv\Scripts\python.exe agent.py
   ```
