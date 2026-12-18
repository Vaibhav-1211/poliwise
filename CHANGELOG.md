# Changelog

All notable changes to **Poliwise** are documented in this file.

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
