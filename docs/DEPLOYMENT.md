# Deployment Guide

Poliwise deploys as two independent services connected to managed PostgreSQL (Supabase) and OpenRouter:
- **Frontend (`frontend/`):** Static React/Vite bundle deployed to **Vercel**.
- **Backend (`backend/`):** Async FastAPI service deployed to a Python host (worked example below uses **Render**).

---

## 1. Deploy the Backend (Render Example)

1. In Render, create a new **Web Service** connected to your repository.
2. Configure the service settings:
   - **Root Directory:** `backend`
   - **Runtime:** Python 3 (3.11+)
   - **Build Command:**
     ```bash
     pip install -r requirements.txt
     ```
   - **Start Command:**
     ```bash
     uvicorn main:app --host 0.0.0.0 --port $PORT
     ```
3. Set the environment variables in Render:

   | Variable | Value |
   |----------|-------|
   | `DATABASE_URL` | `postgresql+asyncpg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres` |
   | `OPENROUTER_API_KEY` | Your production OpenRouter API key (`sk-or-v1-...`) |
   | `OPENROUTER_MODEL` | Primary chat model (e.g. `openai/gpt-4o-mini`) |
   | `OPENROUTER_FALLBACK_MODELS` | Optional comma-separated backup models |
   | `OPENROUTER_MAX_TOKENS` | `1024` |
   | `OPENROUTER_TIMEOUT_SECONDS` | `60` |
   | `OPENROUTER_DISABLE_REASONING` | `true` |
   | `ALLOWED_ORIGINS` | `https://<your-poliwise-url>.vercel.app` (no trailing slash) |
   | `APP_URL` | `https://<your-poliwise-url>.vercel.app` |
   | `APP_NAME` | `Poliwise` |
   | `ENABLE_DEMO_RESET` | `true` for public demo, or `false` to disable `POST /conversations/{id}/reset` |

4. Deploy the service and verify `https://<your-backend-host>/docs` loads **Poliwise API**.
5. Run `python seed.py` once (via Render Shell or locally against the production `DATABASE_URL`) if starting from an empty database.

---

## 2. Deploy the Frontend (Vercel)

1. In Vercel, import the repository and create a new project.
2. Configure build settings:
   - **Root Directory:** `frontend`
   - **Framework Preset:** Vite
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Add the environment variable:
   - `VITE_API_URL` = `https://<your-backend-host>` *(no trailing slash; must match the deployed Render URL)*
4. Deploy. Once Vercel assigns your production domain (e.g. `https://<your-poliwise-url>.vercel.app`), ensure that exact origin is set in the backend's `ALLOWED_ORIGINS` and `APP_URL` environment variables, then redeploy/restart the backend if needed.

---

## 3. Keeping `ALLOWED_ORIGINS` and `VITE_API_URL` Aligned

- `ALLOWED_ORIGINS` is parsed in [`backend/main.py`](../backend/main.py) by splitting on `,` and stripping whitespace.
- Origins must match the browser's `Origin` header **exactly**: include `https://`, exclude trailing slashes (`/`) and paths.
- If you also test preview deployments or local Vite against the production API, list them comma-separated (for example: `https://<your-poliwise-url>.vercel.app,http://localhost:5173`).
- Because `VITE_API_URL` is inlined by Vite at build time, changing `VITE_API_URL` in Vercel requires triggering a new frontend build/redeploy.

---

## 4. Pre-Launch Checklist

- [ ] **Dedicated production OpenRouter key:** Create a separate OpenRouter key for production with an explicit monthly/total spend cap rather than reusing a personal development key.
- [ ] **No `.env` files committed:** Confirm `git status` and repository history contain only `.env.example` templates and zero real credentials.
- [ ] **CORS locked down:** Verify `ALLOWED_ORIGINS` in production includes only your real frontend URL(s) (remove `http://localhost:5173` if not needed in production).
- [ ] **Supabase Session pooler verified:** Confirm `DATABASE_URL` uses port `5432` and `postgresql+asyncpg://`.
- [ ] **Smoke test completed:** Open `https://<your-poliwise-url>.vercel.app`, confirm conversation `#1` loads, test **Generate Reply**, inspect **Context used by AI**, edit, and **Approve & Send**.
- [ ] **Demo reset policy set:** Decide whether `ENABLE_DEMO_RESET` should remain `true` (public demo) or be set to `false` (returns `403` and disables **Start fresh**).
- [ ] **Demo data hygiene:** If migrating from demo data to real brands/policies, replace the seeded `BrewNest Coffee Co.` records before exposing the deployment to agents.

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
