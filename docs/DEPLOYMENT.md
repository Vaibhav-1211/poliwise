# Deployment Guide

Poliwise deploys as two independent services connected to managed PostgreSQL (Supabase) and OpenRouter:
- **Frontend (`frontend/`):** Static React/Vite bundle deployed to **Vercel** (`https://poliwise.vercel.app`).
- **Backend (`backend/`):** Async FastAPI service deployed to **Railway** (`<your-railway-public-url>`).

---

## 1. Deploy the Backend (Railway)

1. In Railway, create a new project and add a service connected to your private repository.
2. Open the service **Settings**:
   - **Root Directory:** `backend`
   - **Build:** Railway detects Python and installs `requirements.txt`.
   - **Start Command:**
     ```bash
     uvicorn main:app --host 0.0.0.0 --port $PORT
     ```
3. Set the environment variables in Railway:

   | Variable | Value |
   |----------|-------|
   | `DATABASE_URL` | `postgresql+asyncpg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres` |
   | `OPENROUTER_API_KEY` | Your production OpenRouter API key (`sk-or-v1-...`) |
   | `OPENROUTER_MODEL` | Primary chat model (e.g. `openai/gpt-4o-mini`) |
   | `OPENROUTER_FALLBACK_MODELS` | Optional comma-separated backup models |
   | `OPENROUTER_MAX_TOKENS` | `1024` |
   | `OPENROUTER_TIMEOUT_SECONDS` | `60` |
   | `OPENROUTER_DISABLE_REASONING` | `true` |
   | `ALLOWED_ORIGINS` | `https://poliwise.vercel.app` *(exact origin, `https://`, no trailing slash)* |
   | `APP_URL` | `https://poliwise.vercel.app` *(exact origin, `https://`, no trailing slash)* |
   | `APP_NAME` | `Poliwise` |
   | `ENABLE_DEMO_RESET` | `true` for the public demo, or `false` to disable `POST /conversations/{id}/reset` (returns `403`) |

4. Under **Settings → Networking**, click **Generate Domain** to assign your public HTTPS URL (`<your-railway-public-url>`).
5. Verify `<your-railway-public-url>/docs` loads **Poliwise API**.
6. If starting from an empty database, run `python seed.py` once against the production `DATABASE_URL` (via Railway CLI/shell or locally).

### Alternative: Render
The same `backend/` service also runs on Render as a Python Web Service with **Root Directory** `backend`, **Build Command** `pip install -r requirements.txt`, **Start Command** `uvicorn main:app --host 0.0.0.0 --port $PORT`, and the exact same environment variables above.

---

## 2. Deploy the Frontend (Vercel)

1. In Vercel, import the private repository and create a new project.
2. Configure build settings:
   - **Root Directory:** `frontend`
   - **Framework Preset:** Vite
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Add the environment variable:
   - `VITE_API_URL` = `<your-railway-public-url>` *(no trailing slash; must match the Railway public domain)*
4. Deploy. The production app is served at `https://poliwise.vercel.app`.
   - Because Vite inlines `VITE_API_URL` at build time, **changing `VITE_API_URL` requires triggering a Vercel redeploy**.

---

## 3. Keeping `ALLOWED_ORIGINS`, `APP_URL`, and `VITE_API_URL` Aligned

- `ALLOWED_ORIGINS` is parsed in [`backend/main.py`](../backend/main.py) by splitting on `,` and stripping whitespace.
- Both `ALLOWED_ORIGINS` and `APP_URL` must match the exact Vercel URL (`https://poliwise.vercel.app`) — include `https://`, exclude trailing slashes (`/`) and paths.
- If you also test local Vite against the production API, list origins comma-separated (for example: `https://poliwise.vercel.app,http://localhost:5173`).

---

## 4. Database Security (Supabase RLS)

- Enable **Row Level Security (RLS)** on all 7 tables (`brands`, `knowledge_base`, `customers`, `orders`, `conversations`, `messages`, `reply_logs`) with **no policies**.
- Because the Railway backend connects directly as the `postgres` role over the Session pooler (port `5432`), it bypasses RLS while the Supabase Data API (`anon` key) is completely locked out.

---

## 5. Pre-Launch Checklist

- [ ] **Dedicated production OpenRouter key:** Use a separate OpenRouter key with an explicit monthly/total spend cap rather than a personal development key.
- [ ] **No `.env` files tracked:** Confirm repository history contains only `.env.example` templates and zero real credentials.
- [ ] **CORS locked down:** Confirm `ALLOWED_ORIGINS` is set to `https://poliwise.vercel.app` (no trailing slash).
- [ ] **Supabase Session pooler & RLS verified:** Confirm `DATABASE_URL` uses `postgresql+asyncpg://` on port `5432` and RLS is enabled on all 7 tables with no policies.
- [ ] **Demo reset policy set:** Confirm `ENABLE_DEMO_RESET` is `true` for the public demo or `false` if visitors should not reset replies.
- [ ] **Demo data hygiene:** If adapting Poliwise beyond the portfolio demo, replace the fictional `BrewNest Coffee Co.` seed data before exposing it to real agents.
- [ ] **Link previews checked:** Verify `https://poliwise.vercel.app/og-image.png` loads (`1200×630`) and static Open Graph / Twitter tags appear in page source.

---

## 6. Post-Launch Smoke Test

1. **API docs:** Open `<your-railway-public-url>/docs` and confirm **Poliwise API** renders (`200 OK`) with all 4 endpoints.
2. **Conversation load:** Open `<your-railway-public-url>/conversations/1` (or `https://poliwise.vercel.app`) and confirm BrewNest Coffee Co., Elena Marlowe, the BrewNest Pour-Over Kettle 1L order, and her cracked-lid message load cleanly.
3. **Generate reply:** Click **Generate Reply**, confirm a grounded draft appears, and expand **Context used by AI**.
4. **Edit & approve:** Lightly edit the draft, click **Approve & Send**, and verify the sent message persists after a full page reload.
5. **Start fresh:** Click **Start fresh → Clear** and confirm only Elena's original customer message remains (leaving the shared demo clean).

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
