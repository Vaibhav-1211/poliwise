# Changelog

All notable changes to **Poliwise** are documented in this file.

## v1.0.2 — 2026-12-19

### Added
- **Link-preview metadata & icons:** Added static Open Graph and Twitter/X Card tags (`canonical`, `theme-color`, absolute URLs for `https://poliwise.vercel.app`), `og-image.png` (`1200×630`), `og-image-square.png` (`600×600`), and `apple-touch-icon.png` (`180×180`).
- **Production deployment:** Deployed frontend to Vercel (`https://poliwise.vercel.app`) and backend to Railway (`backend/` root, `uvicorn main:app --host 0.0.0.0 --port $PORT`) backed by Supabase PostgreSQL and OpenRouter.
- **Database RLS hardening:** Enabled Row Level Security (RLS) on all 7 Supabase tables with no policies, locking out the Data API (`anon` key) while the backend connects directly as the `postgres` role.

### Changed
- **Documentation updates:** Updated `README.md`, `docs/DEPLOYMENT.md`, `docs/SECURITY.md`, `docs/API.md`, `docs/SETUP.md`, `docs/ARCHITECTURE.md`, and `docs/DATABASE.md` to reflect Railway + Vercel deployment, RLS, all 4 endpoints, and the current 10-test suite.
- Production API URL removed from public-facing docs.

---

## v1.0.1 — Demo Reset, Failure Diagnostics & Responsive Layout

### Added
- **Conversation reset endpoint (`POST /conversations/{id}/reset`):** Clears `reply_logs` and `"agent"`/`"ai"` messages in one transaction while preserving customer messages and parent records. Gated by `ENABLE_DEMO_RESET` (default `"true"`; returns `403` when disabled).
- **Start fresh & Clear draft UI controls:** Header **Start fresh** button with confirmation modal (handles `403` by disabling with a tooltip) and **Clear draft** button in `RightPanel` to discard unapproved drafts.
- **Concise LLM failure logging:** Single-line per-attempt diagnostics in `backend/llm.py` (model ID, status/`timeout`/`empty`, first 200 chars of sanitized provider message with no secrets/prompts) and `generate-reply failed: <ExceptionType>` in `backend/main.py`.
- **Responsive layout (320px–desktop):** Single-column stacked layout with normal page scrolling below `lg` (`< 1024px`), 40/60 split workspace on desktop, `dvh` viewport sizing, safe-area-aware sticky Approve footer, 16px mobile textarea text (no iOS zoom), `>= 44px` touch action buttons, and accessible focus rings.
- **Unit tests:** Added `backend/tests/test_reset.py` covering reset logic, `404` unknown conversation, and `403` disabled state.

### Fixed
- **Draft editor stability & safe formatting:** Empty draft text keeps the editor mounted with **Approve & Send** disabled and a `"Reply can't be empty"` hint; `**bold**` and line breaks render safely via React elements (reused across `MessageBubble` and the **Sent to Customer** card) with no `dangerouslySetInnerHTML`.

---

## v1.0.0 — Poliwise Initial Release

### Added
- **Poliwise UI (`frontend/`):** Two-column React + Vite + TailwindCSS workspace showing brand/customer context, order details, message history, and the **Reply Draft** review/edit/approve workflow with expandable retrieved KB context.
- **Poliwise API (`backend/`):** FastAPI service exposing `GET /conversations/{conversation_id}`, `POST /generate-reply`, and `POST /reply-logs/{log_id}` backed by async SQLAlchemy and PostgreSQL.
- **Anti-hallucination guardrails:** Keyword-based KB retrieval (with dual `return` + `refund` retrieval on damage terms) and a grounded system prompt that escalates out-of-window or ambiguous requests to human review.
- **Hardened OpenRouter integration:** `LLMError` empty/null-content guard, configurable `OPENROUTER_MAX_TOKENS` (`1024`), `OPENROUTER_TIMEOUT_SECONDS` (`60`), `OPENROUTER_DISABLE_REASONING` (`true`) with automatic 400 fallback, bounded retries (`2s`, `4s`) on `429`/`502`/`503`/`504`/timeouts, and ordered `OPENROUTER_FALLBACK_MODELS`.
- **Transactional reply approval:** Approving a draft in `POST /reply-logs/{log_id}` updates `reply_logs` and idempotently persists a `sender="ai"` message in `messages` within the same database transaction; the frontend re-fetches the conversation on approval.
- **Connection pool resilience:** Configured `pool_pre_ping=True` and `pool_recycle=300` in `backend/database.py` for hosted PostgreSQL poolers.
- **Demo seed script & unit tests:** Idempotent `backend/seed.py` (BrewNest Coffee Co. / Elena Marlowe demo scenario) and mocked `httpx` unit tests in `backend/tests/test_llm.py`.

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
