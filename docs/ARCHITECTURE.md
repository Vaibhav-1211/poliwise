# Architecture

Poliwise is a two-tier web application backed by PostgreSQL and the OpenRouter Chat Completions API. It is designed around **policy-grounded generation** and **human-in-the-loop approval** so support agents remain accountable for every customer-facing reply.

---

## Components and Responsibilities

| Component | Path | Responsibility |
|-----------|------|----------------|
| **React SPA** | [`frontend/src/App.jsx`](../frontend/src/App.jsx) | Responsive workspace (stacked below `lg`, 40/60 split on desktop); loads conversation `#1`, coordinates approvals and **Start fresh** reset |
| **Left Panel** | [`frontend/src/components/LeftPanel.jsx`](../frontend/src/components/LeftPanel.jsx) | Displays brand name, customer name, latest order card, and message timeline |
| **Right Panel** | [`frontend/src/components/RightPanel.jsx`](../frontend/src/components/RightPanel.jsx) | Triggers AI draft generation, tracks agent edits, clears drafts, displays retrieved KB entries, and sends approvals |
| **API Client** | [`frontend/src/api.js`](../frontend/src/api.js) | Axios instance targeting `VITE_API_URL` (default `http://localhost:8000`) |
| **FastAPI App** | [`backend/main.py`](../backend/main.py) | Exposes 4 HTTP endpoints (including `POST /conversations/{id}/reset`), configures CORS via `ALLOWED_ORIGINS`, maps LLM failures to `502` |
| **CRUD Layer** | [`backend/crud.py`](../backend/crud.py) | Eager conversation loading, keyword KB matching, `reply_logs` creation, transactional approval and demo reset |
| **LLM Client** | [`backend/llm.py`](../backend/llm.py) | Builds anti-hallucination system prompts and executes hardened OpenRouter requests |
| **ORM & Schemas** | [`backend/models.py`](../backend/models.py), [`backend/schemas.py`](../backend/schemas.py) | 7 SQLAlchemy models and Pydantic request/response validation |
| **DB Engine** | [`backend/database.py`](../backend/database.py) | Async SQLAlchemy engine (`asyncpg`) with `pool_pre_ping=True` and `pool_recycle=300` |

---

## (a) System Context and Component Diagram

```mermaid
flowchart LR
    Agent["Support Agent Browser"] -->|"HTTPS / Localhost"| Frontend["React + Vite Frontend (frontend/)"]
    Frontend -->|"Axios JSON over HTTP"| API["FastAPI Backend (backend/main.py)"]
    API -->|"crud.py + database.py"| DB[("PostgreSQL / Supabase (RLS enabled)")]
    API -->|"llm.py (httpx)"| OpenRouter["OpenRouter Chat Completions API"]
```

---

## (b) Generate Reply to Approve Flow

```mermaid
sequenceDiagram
    actor Agent
    participant UI as "Frontend (RightPanel / App)"
    participant API as "FastAPI (backend/main.py)"
    participant DB as "PostgreSQL (crud.py)"
    participant LLM as "OpenRouter (llm.py)"

    Agent->>UI: Click "Generate Reply"
    UI->>API: POST /generate-reply {"conversation_id": 1}
    API->>DB: Load conversation, latest customer message, order, matching KB entries
    API->>LLM: call_openrouter(system_prompt, customer_message)
    alt Model returns valid text
        LLM-->>API: Non-empty draft string
        API->>DB: INSERT reply_logs (status="draft", ai_generated_response)
        API-->>UI: 200 {reply_log_id, ai_generated_response, retrieved_context}
        UI-->>Agent: Show editable draft + collapsible KB context
    else LLMError or httpx.HTTPError
        LLM-->>API: Exception raised (no reply_logs row written)
        API-->>UI: 502 {"detail": "The AI service is temporarily unavailable. Please try again."}
    end

    Agent->>UI: Edit draft (optional) and click "Approve & Send"
    UI->>API: POST /reply-logs/{id} {agent_edited_response, final_response, status: "approved"}
    API->>DB: Update reply_logs + insert Message(sender="ai") if first approval
    API-->>UI: 200 ReplyLogSchema
    UI->>API: GET /conversations/1
    API-->>UI: 200 ConversationDetailSchema (includes persisted "ai" message)
    UI-->>Agent: LeftPanel displays sent message
```

---

## (c) OpenRouter LLM Call, Retries, Reasoning Toggle, and Fallback Flow

```mermaid
flowchart TD
    Start["call_openrouter(system_prompt, user_message)"] --> BuildList["Model list: OPENROUTER_MODEL + OPENROUTER_FALLBACK_MODELS"]
    BuildList --> NextModel{"Next model available?"}
    NextModel -- "No" --> RaiseErr["Raise last LLMError or HTTPError (API returns 502)"]
    NextModel -- "Yes" --> BuildPayload["Build payload: temp=0.3, max_tokens=OPENROUTER_MAX_TOKENS"]
    BuildPayload --> ReasoningCheck{"OPENROUTER_DISABLE_REASONING is true?"}
    ReasoningCheck -- "Yes" --> AddReasoning["Add reasoning: enabled=false"]
    ReasoningCheck -- "No" --> AttemptLoop["Attempt 0..2 (max 2 retries)"]
    AddReasoning --> AttemptLoop
    AttemptLoop --> PostReq["POST /chat/completions"]
    PostReq --> Is400Reasoning{"HTTP 400 mentioning reasoning?"}
    Is400Reasoning -- "Yes" --> StripRetry["Strip reasoning field and retry once"]
    Is400Reasoning -- "No" --> CheckStatus{"Status or exception?"}
    StripRetry --> CheckStatus
    CheckStatus -- "2xx" --> Extract["Extract choices[0].message.content"]
    Extract --> EmptyCheck{"Missing choices or blank content?"}
    EmptyCheck -- "Yes" --> RaiseLLM["Raise LLMError with finish_reason"]
    RaiseLLM --> NextModel
    EmptyCheck -- "No" --> LogModel["Log winning model id and return text"]
    CheckStatus -- "400 / 401 / 402 / 404" --> NextModel
    CheckStatus -- "429 / 502 / 503 / 504 / Timeout" --> CanRetry{"Attempts left (< 2 retries)?"}
    CanRetry -- "Yes" --> Sleep["await asyncio.sleep(2s then 4s)"]
    Sleep --> AttemptLoop
    CanRetry -- "No" --> NextModel
```

---

## Design Decisions and Trade-Offs

### 1. Keyword Retrieval vs. Vector Search
- **Current choice:** Case-insensitive keyword matching in `crud.get_relevant_kb_entries()`.
- **Why:** For a small, structured policy set (4 categories per brand), keyword matching is deterministic, zero-cost, requires no embedding pipeline, and makes it obvious in the UI why a policy was retrieved.
- **Trade-off:** Synonyms or phrasing outside `CATEGORY_KEYWORDS` fall back to returning all KB rows for that brand, which increases prompt size and fails to scale to large multi-page help centers. The retrieval function is isolated in `crud.py` so it can be swapped for `pgvector` similarity search later.

### 2. Human-in-the-Loop Approval
- **Current choice:** AI replies are generated as `"draft"` records and never sent automatically; an agent must inspect and click **Approve & Send**, which updates `reply_logs` and writes the `"ai"` message to `messages` in one transaction.
- **Why:** Prevents unreviewed policy errors from reaching customers and creates a clean audit log comparing `ai_generated_response` vs. `agent_edited_response`.
- **Trade-off:** Adds a manual review step per ticket rather than supporting auto-send on low-risk categories.

### 3. Why `temperature = 0.3`
- **Current choice:** `payload["temperature"] = 0.3` in `backend/llm.py`.
- **Why:** Support replies require factual consistency with policy text rather than creative variation. Lowering temperature keeps wording focused and reduces the chance of inventing timelines, promotions, or exceptions.
- **Trade-off:** Slightly less varied phrasing across repeated generations.

### 4. Why an Empty-Output Guard (`LLMError`) Exists
- **Current choice:** `_extract_reply_text()` rejects missing `choices`, `None`, or whitespace-only `content` and raises `LLMError` with `finish_reason`; `main.py` catches it before writing to `reply_logs`.
- **Why:** Reasoning models on OpenRouter can spend the entire `max_tokens` budget on internal `reasoning` tokens (`finish_reason: "length"`), returning `message.content: null`. Without this guard, FastAPI fails schema validation with a `500` error and leaves an unusable `reply_logs` row with `ai_generated_response = NULL`. Disabling reasoning by default and guarding empty text converts silent model failure into automatic fallback or a clean `502` response.

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
