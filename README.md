# Poliwise

**Policy-grounded replies for support teams.**

Poliwise helps customer support agents draft accurate, policy-grounded responses to customer messages without letting an AI model guess or invent refund and return eligibility. When a customer writes in, Poliwise retrieves the relevant brand policy entries from PostgreSQL via keyword matching, pairs them with the customer's order dates and status, and drafts a reply through OpenRouter for human review, editing, and one-click approval.

**Live demo:** [https://poliwise.vercel.app](https://poliwise.vercel.app)  
*(The live demo uses fictional BrewNest Coffee Co. data. Clicking **Start fresh** clears replies in the shared demo conversation for everyone. Source code is private; a walkthrough is available on request.)*

---

## The Problem It Solves

Customer support teams often hesitate to adopt AI drafts because language models can hallucinate policy promises—for example, telling a customer they qualify for a refund when their order was delivered weeks past the policy window, or flatly rejecting a customer who might qualify for an exception.

Poliwise constrains the model to retrieved policy text and real order metadata, flags uncertainty rather than fabricating eligibility decisions, and keeps a human agent in control before any reply is sent.

## Key Features

- **Policy-grounded drafting:** Retrieves matching brand policies from the `knowledge_base` table and passes only those entries plus order details to the LLM.
- **Anti-hallucination guardrails:** Instructs the model never to confirm or deny refund/return eligibility when facts fall outside stated windows, escalating edge cases to human review.
- **Human-in-the-loop review:** Agents inspect the exact retrieved context entries, edit the AI draft freely (tracked via an `Edited` badge), and approve when ready.
- **Transactional persistence & audit trail:** Approving a draft updates `reply_logs` (`ai_generated_response`, `agent_edited_response`, `final_response`, `status="approved"`) and persists the final `"ai"` message to `messages` in the same database transaction (idempotently).
- **Resilient OpenRouter client:** Handles empty/null model outputs (`LLMError`), retries transient errors (`429`, `502`, `503`, `504`, timeouts) with backoff (`2s`, `4s`), logs concise single-line failure diagnostics without secrets, supports disabling reasoning tokens, and falls back across configured models.
- **Demo reset & draft controls:** One-click **Start fresh** button (backed by `POST /conversations/{id}/reset`, gated by `ENABLE_DEMO_RESET`) clears replies while preserving customer messages; **Clear draft** discards an unapproved local draft.
- **Safe message formatting:** Renders simple Markdown bold (`**text**`) and line breaks via pure React elements (no `dangerouslySetInnerHTML`) in both `MessageBubble` and the **Sent to Customer** preview.
- **Responsive on mobile, tablet and desktop:** Single-column stacked flow on phones/tablets (`< lg`) with safe-area-aware sticky controls, and a 40/60 split workspace on desktop (`≥ lg`).
- **Social link previews & icons:** Static Open Graph, Twitter/X Card metadata, `og-image.png`, `og-image-square.png`, and `apple-touch-icon.png` baked into the built HTML.
- **RLS-locked database:** Row Level Security (RLS) is enabled on all 7 Supabase PostgreSQL tables with no policies, locking out the Data API (`anon` key) while the backend connects directly as the `postgres` role.
- **Automated unit tests:** 10 passing `pytest` tests covering LLM retry/fallback guards and conversation reset logic.

## How the Anti-Hallucination Approach Works

1. **Scoped retrieval ([`backend/crud.py`](backend/crud.py)):** The latest customer message is scanned for category keywords (`refund`, `return`, `shipping`, `cancellation`). Damage terms like `"broken"`, `"damaged"`, and `"defective"` intentionally trigger dual retrieval of both `return` and `refund` policies so the model has the complete picture.
2. **Strict prompt grounding ([`backend/llm.py`](backend/llm.py)):** The system prompt passes today's date, the retrieved policy snippets, and the customer's order dates/status, instructing the model to rely exclusively on those facts and escalate uncertain or out-of-window cases to a human agent.
3. **Transparent review ([`frontend/src/components/RightPanel.jsx`](frontend/src/components/RightPanel.jsx)):** Agents can expand **Context used by AI** to verify which policy entries were injected before approving.

---

## Architecture at a Glance

```mermaid
flowchart LR
    User["Support Agent / Demo Visitor"] --> Vercel["Frontend (Vercel: React + Vite + Tailwind)"]
    Vercel -->|"HTTPS JSON API"| Railway["Backend (Railway: FastAPI)"]
    Railway -->|"asyncpg / RLS enabled"| Supabase[("PostgreSQL (Supabase, port 5432)")]
    Railway -->|"httpx / retries & fallbacks"| OpenRouter["OpenRouter Chat Completions API"]
```

## Deployment

- **Frontend:** [Vercel](https://poliwise.vercel.app) (`frontend/` root, Vite static build)
- **Backend:** Railway (`backend/` root, `uvicorn main:app --host 0.0.0.0 --port $PORT`)
- **Database:** Supabase PostgreSQL (Session pooler on port `5432`, RLS enabled on all 7 tables)
- **LLM:** OpenRouter Chat Completions API

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the full Railway + Vercel guide and smoke test.

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| Frontend | React 18, Vite 5, TailwindCSS 3, Axios (deployed on Vercel) |
| Backend | FastAPI, Python 3.11+, SQLAlchemy (async), asyncpg, httpx, Pydantic v2 (deployed on Railway) |
| Database | PostgreSQL on Supabase (Session pooler, port `5432`, RLS enabled) |
| LLM | OpenRouter Chat Completions API (configurable model + fallback chain) |
| Testing | pytest (10 mocked unit tests, no live network calls) |

---

## Quick Start

1. **Configure environment files:**
   - Copy `backend/.env.example` to `backend/.env` and fill in your Supabase Session pooler `DATABASE_URL` (port `5432`, `postgresql+asyncpg://` prefix) and `OPENROUTER_API_KEY`.
   - Copy `frontend/.env.example` to `frontend/.env` (`VITE_API_URL=http://localhost:8000`).
2. **Set up the backend:**
   ```bash
   cd backend
   python -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **Seed the demo database (BrewNest Coffee Co. / Elena Marlowe):**
   ```bash
   python seed.py
   ```
4. **Start the backend API (`http://localhost:8000`):**
   ```bash
   uvicorn main:app --reload
   ```
5. **Start the frontend (`http://localhost:5173`):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

See [docs/SETUP.md](docs/SETUP.md) for OS-specific instructions, Supabase pooler notes, and troubleshooting.

---

## Project Structure

```text
poliwise/
├── backend/
│   ├── tests/
│   │   ├── test_llm.py          # Unit tests for OpenRouter retries, fallbacks, and guards
│   │   └── test_reset.py        # Unit tests for reset logic, 404, and 403 gating
│   ├── .env.example             # Backend environment variable template
│   ├── crud.py                  # Database queries, keyword KB retrieval, transactional approval/reset
│   ├── database.py              # Async SQLAlchemy engine (pool_pre_ping, pool_recycle=300)
│   ├── llm.py                   # OpenRouter client, prompt builder, retry/fallback & failure logging
│   ├── main.py                  # FastAPI app, CORS setup, 4 API endpoints
│   ├── models.py                # SQLAlchemy ORM models (7 tables)
│   ├── requirements.txt         # Runtime Python dependencies
│   ├── requirements-dev.txt     # Development dependencies (pytest)
│   ├── schemas.py               # Pydantic request/response schemas
│   └── seed.py                  # Idempotent demo data seeder with --reset (BrewNest Coffee Co.)
├── docs/                        # Detailed documentation set
├── frontend/
│   ├── public/
│   │   ├── apple-touch-icon.png # 180x180 iOS home-screen icon (PW badge)
│   │   ├── favicon.svg          # Poliwise SVG icon
│   │   ├── og-image.png         # 1200x630 Open Graph / Twitter preview image
│   │   └── og-image-square.png  # 600x600 square preview fallback
│   ├── src/
│   │   ├── components/
│   │   │   ├── LeftPanel.jsx    # Brand/customer header, order card, message history
│   │   │   ├── MessageBubble.jsx# Chat message bubble (customer / agent / ai)
│   │   │   └── RightPanel.jsx   # Generate, edit, inspect context, and approve workflow
│   │   ├── App.jsx              # Two-column layout and conversation fetching
│   │   ├── api.js               # Axios API client helpers
│   │   ├── index.css            # TailwindCSS directives
│   │   └── main.jsx             # React entry point
│   ├── .env.example             # Frontend environment variable template
│   ├── index.html               # HTML shell and metadata
│   ├── package.json             # Frontend manifest (poliwise-frontend)
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   └── vite.config.js
├── .gitignore
├── CHANGELOG.md
└── README.md
```

---

## Environment Variables

### Backend (`backend/.env`)

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | Yes | — | Async Postgres URL (`postgresql+asyncpg://...`, use Supabase Session pooler port `5432`) |
| `OPENROUTER_API_KEY` | Yes | — | OpenRouter API key |
| `OPENROUTER_MODEL` | No | `openai/gpt-4o-mini` | Primary OpenRouter chat model ID |
| `OPENROUTER_MAX_TOKENS` | No | `1024` | Max completion tokens per OpenRouter call |
| `OPENROUTER_TIMEOUT_SECONDS` | No | `60` | HTTP request timeout in seconds |
| `OPENROUTER_FALLBACK_MODELS` | No | `""` | Comma-separated fallback OpenRouter model IDs |
| `OPENROUTER_DISABLE_REASONING` | No | `true` | Sends `"reasoning": {"enabled": false}` (auto-retries without it if rejected with HTTP 400) |
| `ALLOWED_ORIGINS` | No | `http://localhost:5173,http://localhost:3000` | Comma-separated allowed CORS origins |
| `APP_URL` | No | `http://localhost:5173` | Sent as `HTTP-Referer` header to OpenRouter |
| `APP_NAME` | No | `Poliwise` | Sent as `X-Title` header to OpenRouter |
| `ENABLE_DEMO_RESET` | No | `true` | Enables `POST /conversations/{id}/reset` (set `false` to disable with HTTP `403`) |

### Frontend (`frontend/.env`)

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `VITE_API_URL` | No | `http://localhost:8000` | Base URL for the Poliwise FastAPI backend |

---

## Usage Walkthrough (Demo Data)

The seed script creates fictional demo data for **BrewNest Coffee Co.** and customer **Elena Marlowe** (whose **BrewNest Pour-Over Kettle 1L** was delivered 20 days prior to initial seeding—outside both the 7-day refund window and 10-day return window):

1. Open `http://localhost:5173` (or the live demo at [https://poliwise.vercel.app](https://poliwise.vercel.app)). The left panel shows Elena Marlowe's order details and her message reporting a cracked lid.
2. Click **Generate Reply**. The backend matches relevant KB entries (falling back to all 4 when keywords do not match), calls OpenRouter, creates a `draft` row in `reply_logs`, and populates the draft textarea.
3. Expand **Context used by AI** to inspect the retrieved KB entries.
4. Edit the draft if desired (an **Edited** badge appears when modified), or click **Clear draft** to discard it.
5. Click **Approve & Send**. The backend marks the `reply_logs` row `approved`, inserts a persisted `"ai"` message into `messages`, and the UI refreshes `GET /conversations/1` so the sent message appears in the conversation history.
6. Click **Start fresh → Clear** to remove replies and reset the conversation back to Elena's original message.

---

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — system overview, Mermaid diagrams, and design trade-offs
- [AI Guardrails](docs/AI_GUARDRAILS.md) — keyword retrieval, prompt rules, failure handling, and manual testing
- [API Reference](docs/API.md) — endpoints, schemas, error codes, and `curl` examples
- [Database](docs/DATABASE.md) — schema, relationships, ER diagram, and seed notes
- [Setup Guide](docs/SETUP.md) — local setup, Supabase/OpenRouter configuration, tests, and troubleshooting
- [Deployment](docs/DEPLOYMENT.md) — Vercel + Railway deployment guide, pre-launch checklist, and smoke test
- [Security](docs/SECURITY.md) — secrets handling, CORS, current gaps, and hardening roadmap
- [Changelog](CHANGELOG.md) — release history

---

## Roadmap

- **Semantic KB retrieval:** Replace keyword matching in `crud.py` with `pgvector` similarity search for larger knowledge bases.
- **Conversation picker:** Add a thread list and selector instead of the hardcoded `CONVERSATION_ID = 1` in `App.jsx`.
- **Authentication:** Add agent login and session/JWT enforcement on API endpoints.
- **Multi-tenant isolation:** Scope conversations, brands, and knowledge base queries by authenticated tenant/organization.

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
