# Smiley — Cloud Deployment Guide (Free-First)

## 1. Pre-Deployment Security Check & Initial Git Commit

Verify that `.env` files are **not** tracked before pushing to GitHub:

```powershell
cd C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley
git status -s
```

Confirm `backend/.env` and `frontend/.env` do **not** appear in `git status`, then commit:

```powershell
git add .
git commit -m "feat: Smiley M1 foundation (schema, FastAPI, free-first AI, React Command Centre)"
```

## 2. Deploy Backend to Render (Free Tier)

1. Push your repository to GitHub.
2. In [Render](https://render.com), choose **New → Blueprint** (or **New → Web Service** pointing to `backend/`).
3. Render will detect `render.yaml` (`rootDir: backend`, `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`, `healthCheckPath: /health`).
4. Set these environment variables in Render's dashboard:
   - `SUPABASE_URL`: your Supabase project URL
   - `SUPABASE_PUBLISHABLE_KEY`: your Supabase publishable/anon key
   - `CORS_ORIGINS`: your Vercel production URL (e.g. `https://smiley.vercel.app`)
   - `ENVIRONMENT`: `production`
   - `AI_PROVIDER`: `none` (or `gemini` + `GEMINI_API_KEY` when ready)
5. Verify `https://<your-render-service>.onrender.com/health` returns `{"status":"ok","service":"smiley-api","environment":"production"}`.

## 3. Deploy Frontend to Vercel (Free Tier)

1. In [Vercel](https://vercel.com), import your GitHub repository and set **Root Directory** to `frontend`.
2. Vercel auto-detects Vite (`npm run build`, output `dist`), and `frontend/vercel.json` handles React Router SPA rewrites.
3. Set these Environment Variables in Vercel:
   - `VITE_SUPABASE_URL`: your Supabase project URL
   - `VITE_SUPABASE_PUBLISHABLE_KEY`: your Supabase publishable/anon key
   - `VITE_API_BASE_URL`: `https://<your-render-service>.onrender.com`
4. Deploy and copy your Vercel URL.

## 4. Update Supabase Auth URLs

In your Supabase Dashboard → **Authentication → URL Configuration**:
- Set **Site URL** to your Vercel URL (`https://<your-app>.vercel.app`).
- Add `https://<your-app>.vercel.app/**` to **Redirect URLs**.
