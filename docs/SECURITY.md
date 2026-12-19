# Security

This document describes how **Poliwise** handles credentials, logging, CORS, key rotation, and current security boundaries.

---

## 1. Secrets Handling

- **Environment isolation:** All secrets (`DATABASE_URL`, `OPENROUTER_API_KEY`) are loaded via `python-dotenv` / process environment variables and are never hardcoded in source files.
- **`.gitignore` protection:** The root [`.gitignore`](../.gitignore) excludes `.env`, `.env.local`, `.env.*.local`, `backend/.env`, `backend/.env.local`, `frontend/.env`, and `frontend/.env.local`. Only [`backend/.env.example`](../backend/.env.example) and [`frontend/.env.example`](../frontend/.env.example) with placeholder values are tracked.
- **Frontend exposure:** The Vite frontend only reads `VITE_API_URL`. `OPENROUTER_API_KEY` and `DATABASE_URL` stay strictly on the backend.

---

## 2. Logging Boundaries

- **What is logged:**
  - On successful LLM generation, [`backend/llm.py`](../backend/llm.py) logs the winning model identifier (`[llm] OpenRouter response generated using model: <model>`).
  - On failed model attempts, [`backend/llm.py`](../backend/llm.py) logs a single concise line containing the model ID, HTTP status (or `"timeout"` / `"empty"`), and the first 200 characters of the provider error message (`[llm] OpenRouter attempt failed: model=<id> status=<status> message=<snippet>`), redacting `OPENROUTER_API_KEY` if echoed.
  - When `/generate-reply` returns `502`, [`backend/main.py`](../backend/main.py) logs `generate-reply failed: <ExceptionType>` and returns the generic `502` message to the client.
  - Standard Uvicorn access logs record HTTP method, path, and status code.
- **What is never logged or returned:**
  - `OPENROUTER_API_KEY`, `Authorization` headers, `DATABASE_URL`, prompts, and customer messages are never printed to console logs or returned in HTTP error responses.

---

## 3. CORS Configuration

CORS is configured in [`backend/main.py`](../backend/main.py) using `ALLOWED_ORIGINS`:
- Reads a comma-separated list from the `ALLOWED_ORIGINS` environment variable (defaulting locally to `http://localhost:5173,http://localhost:3000`).
- Requests from unlisted origins do not receive an `Access-Control-Allow-Origin` header.
- `allow_credentials=True`, `allow_methods=["*"]`, and `allow_headers=["*"]` are enabled for listed origins; lock `ALLOWED_ORIGINS` strictly to your deployed frontend origin(s) in production.

---

## 4. Database Access (Row Level Security)

- **RLS enabled on all 7 tables:** In Supabase PostgreSQL, Row Level Security (RLS) is enabled on `brands`, `knowledge_base`, `customers`, `orders`, `conversations`, `messages`, and `reply_logs` with **no policies** defined.
- **Data API locked out:** With RLS enabled and zero permissive policies, the public Supabase Data API (`anon` key) cannot read, insert, update, or delete rows in any table.
- **Backend direct access:** The FastAPI backend connects directly as the `postgres` role via the Session pooler (port `5432`), which bypasses RLS so application queries work normally without exposing direct database access to browsers.

---

## 5. Key Rotation

- **OpenRouter API key:**
  1. Generate a new key in OpenRouter with a spend cap.
  2. Update `OPENROUTER_API_KEY` in your hosting environment (and local `backend/.env`).
  3. Restart/redeploy the backend and verify `POST /generate-reply` returns `200`.
  4. Revoke the old key in OpenRouter.
- **Supabase database password:**
  1. Reset the database password in Supabase **Project Settings → Database**.
  2. Update `DATABASE_URL` in your backend host and local `backend/.env`.
  3. Restart the backend and verify `GET /conversations/1` returns `200`.

---

## 6. Current Security Limitations

Poliwise v1.0.2 is a single-workspace portfolio demo with the following known limitations:
- **No authentication or authorization:** Anyone who can reach the backend URL can call `GET /conversations/{id}`, `POST /generate-reply`, and `POST /reply-logs/{id}` without logging in.
- **Unauthenticated demo reset endpoint:** `POST /conversations/{id}/reset` is intentionally unauthenticated for the live demo so visitors can click **Start fresh** to clear replies while preserving the customer message and parent tables. To disable it in shared or production deployments, set `ENABLE_DEMO_RESET=false` (the endpoint returns HTTP `403` and the UI disables the button with a tooltip). Per-visitor conversations and agent authentication are on the roadmap.
- **No rate limiting:** `POST /generate-reply` has no per-user or per-IP rate limit, which could allow OpenRouter quota exhaustion if exposed publicly without an auth proxy or API gateway.
- **No CSRF / session protections:** Not currently applicable without cookie-based auth, but required once authentication is introduced.

---

## 7. Recommended Next Hardening Steps

1. **Add agent authentication:** Require JWT/session auth (e.g., Supabase Auth or OAuth/OIDC) on all FastAPI endpoints.
2. **Enforce tenant/brand authorization:** Scope all `crud.py` queries by the authenticated agent's `brand_id` / organization.
3. **Add rate limiting:** Apply per-agent and per-IP rate limits on `POST /generate-reply` (e.g., via reverse proxy or SlowAPI).
4. **Tighten CORS methods/headers:** Restrict `allow_methods` and `allow_headers` to only `GET`, `POST`, `OPTIONS`, and `Content-Type` / `Authorization`.
5. **Keep Supabase RLS enabled** with no public policies unless you intentionally introduce scoped client-side access with strict tenant policies.

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
