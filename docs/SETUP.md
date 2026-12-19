# Local Setup Guide

This guide walks through setting up **Poliwise** locally on macOS/Linux and Windows, configuring Supabase and OpenRouter, running tests, and resolving common issues. For the live demo, visit [https://poliwise.vercel.app](https://poliwise.vercel.app).

---

## Prerequisites

- **Python 3.11+**
- **Node.js 18+** (with `npm`)
- A **Supabase** project (or any PostgreSQL 14+ instance)
- An **OpenRouter** API key ([openrouter.ai/keys](https://openrouter.ai/keys))

---

## 1. Supabase Setup (Session Pooler Required)

1. Create a new project in the Supabase Dashboard and save your database password.
2. Open **Project Settings → Database → Connection string**.
3. Select the **Session pooler** tab (port **`5432`**).
4. Copy the URI and make two adjustments for SQLAlchemy's `asyncpg` driver:
   - Replace `postgresql://` with `postgresql+asyncpg://`.
   - Remove any `?pgbouncer=true` query suffix if present.

Example format:
```text
postgresql+asyncpg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
```

### Why the Transaction Pooler (Port `6543`) Breaks `asyncpg`
Supabase's Transaction pooler (port `6543`, PgBouncer in transaction pool mode) multiplexes backend connections across clients after each transaction. `asyncpg` caches prepared statements by default, so reusing a pooled backend connection triggers:
```text
asyncpg.exceptions.DuplicatePreparedStatementError: prepared statement "__asyncpg_stmt_1__" already exists
```
Both `backend/database.py` and `backend/seed.py` require **Session pooler** mode (port `5432`) or a direct connection that preserves session state.

---

## 2. OpenRouter Setup

1. Create an API key at [openrouter.ai/keys](https://openrouter.ai/keys).
2. Choose a **chat-completions-compatible** model (`OPENROUTER_MODEL`):
   - **Paid / low-cost models** (e.g. `openai/gpt-4o-mini`, the default) offer higher reliability and stricter instruction following.
   - **Free `:free` models** work for testing, but share upstream provider capacity and can return `429` rate limits.
   - **Avoid non-chat models** (such as decisions or embeddings models) — Poliwise calls `/api/v1/chat/completions`, which rejects non-chat models with HTTP `400`.
   - **Reasoning models:** Poliwise sets `OPENROUTER_DISABLE_REASONING=true` and `OPENROUTER_MAX_TOKENS=1024` by default so reasoning tokens do not consume the entire completion budget and leave `content: null`.
3. Optionally set `OPENROUTER_FALLBACK_MODELS` to a comma-separated list of backup chat models:
   ```env
   OPENROUTER_FALLBACK_MODELS=meta-llama/llama-3.3-70b-instruct:free,openai/gpt-4o-mini
   ```

---

## 3. Backend Setup

### macOS / Linux
```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Windows (Command Prompt / PowerShell)
```bat
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edit `backend/.env` with your real values:
```env
DATABASE_URL=postgresql+asyncpg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=openai/gpt-4o-mini
OPENROUTER_MAX_TOKENS=1024
OPENROUTER_TIMEOUT_SECONDS=60
OPENROUTER_FALLBACK_MODELS=
OPENROUTER_DISABLE_REASONING=true
ALLOWED_ORIGINS=http://localhost:5173
APP_URL=http://localhost:5173
APP_NAME=Poliwise
ENABLE_DEMO_RESET=true
```

### Seed Demo Data
With the virtual environment activated inside `backend/`:
```bash
python seed.py
```
This creates all 7 tables and inserts the **BrewNest Coffee Co. / Elena Marlowe** demo data (idempotent; safe to run multiple times). Use `python seed.py --reset` to wipe and recreate the demo data.

### Start the Backend Server
```bash
uvicorn main:app --reload
```
- API root: `http://localhost:8000`
- OpenAPI docs: `http://localhost:8000/docs`

---

## 4. Frontend Setup

### macOS / Linux
```bash
cd frontend
npm install
cp .env.example .env
```

### Windows
```bat
cd frontend
npm install
copy .env.example .env
```

Verify `frontend/.env`:
```env
VITE_API_URL=http://localhost:8000
```

### Start the Frontend Dev Server
```bash
npm run dev
```
Open `http://localhost:5173`.

---

## 5. Running Unit Tests

Backend unit tests live in [`backend/tests/test_llm.py`](../backend/tests/test_llm.py) and [`backend/tests/test_reset.py`](../backend/tests/test_reset.py) (10 tests total) and use mocked `httpx` / database sessions (no live OpenRouter or database calls).

Inside `backend/` with `venv` activated:
```bash
pip install -r requirements-dev.txt
pytest -v
```

To verify the production frontend bundle builds cleanly:
```bash
cd frontend
npm run build
```

---

## Troubleshooting

| Symptom / Error | Likely Cause | Fix |
|-----------------|--------------|-----|
| `DuplicatePreparedStatementError: prepared statement "__asyncpg_stmt_1__" already exists` | `DATABASE_URL` uses Supabase Transaction pooler (port `6543`) | Switch to the **Session pooler** URI on port `5432` in `backend/.env`. |
| OpenRouter `429 Too Many Requests` (API returns `502`) | Free-tier upstream rate limit or burst limit reached | Wait briefly, configure `OPENROUTER_FALLBACK_MODELS`, or use a paid chat model. |
| OpenRouter `400 Bad Request` mentioning non-chat / decisions endpoint | `OPENROUTER_MODEL` is not a `/chat/completions` model | Set `OPENROUTER_MODEL` to a standard chat model (e.g. `openai/gpt-4o-mini`). |
| OpenRouter `401 Unauthorized` | Invalid or revoked `OPENROUTER_API_KEY` | Verify `OPENROUTER_API_KEY` in `backend/.env` (no extra quotes/spaces). |
| OpenRouter `402 Payment Required` | Account credits exhausted for a paid model | Add credits in OpenRouter or switch to a `:free` model. |
| `LLMError: Model returned no text` (`finish_reason=length`) | Reasoning model spent `OPENROUTER_MAX_TOKENS` on thinking tokens | Keep `OPENROUTER_DISABLE_REASONING=true`, raise `OPENROUTER_MAX_TOKENS`, or add fallback models. |
| Browser blocks requests with CORS error | Frontend origin missing from `ALLOWED_ORIGINS` | Add exact origin (e.g. `http://localhost:5173`, no trailing `/`) to `ALLOWED_ORIGINS` in `backend/.env` and restart `uvicorn`. |
| `httpx.ReadTimeout` or dropped idle DB connection | Slow upstream LLM or stale pooled Postgres connection | Increase `OPENROUTER_TIMEOUT_SECONDS`; verify `pool_pre_ping=True` and `pool_recycle=300` in `backend/database.py`. |

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
