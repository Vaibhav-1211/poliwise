# AI Guardrails

Poliwise is engineered to prevent customer support hallucinations—specifically false promises of refunds/returns or false denials when a request sits outside standard policy windows.

---

## 1. Keyword Retrieval (`backend/crud.py`)

When `POST /generate-reply` runs, `get_relevant_kb_entries(db, brand_id, message_content)` lowercases the latest customer message and checks `CATEGORY_KEYWORDS`:

| Category | Trigger Keywords |
|----------|------------------|
| `refund` | `"refund"`, `"money back"`, `"charge"`, `"payment"`, `"broken"`, `"damaged"`, `"defective"` |
| `return` | `"return"`, `"broken"`, `"damaged"`, `"defective"`, `"replace"`, `"exchange"` |
| `shipping` | `"shipping"`, `"delivery"`, `"ship"`, `"track"`, `"transit"` |
| `cancellation` | `"cancel"`, `"cancellation"` |

### Dual Retrieval on Damage Signals
Physical damage words (`"broken"`, `"damaged"`, `"defective"`) appear in **both** `refund` and `return` so Poliwise retrieves both policies together whenever a message uses those terms. If a message uses phrasing outside `CATEGORY_KEYWORDS` (for example, `"My kettle arrived with a cracked lid. What can I do?"`), the fallback below returns all brand policy entries—including both `return` and `refund`—so the LLM still answers with the complete picture.

### Fallback Behavior
If no keywords match any category, `get_relevant_kb_entries()` returns all `knowledge_base` rows for the brand so the model still receives grounded policy context rather than guessing from pretraining data.

---

## 2. What the System Prompt Enforces (`backend/llm.py`)

`build_system_prompt(brand_name, kb_entries, order_info, today)` constructs the system message injected into every OpenRouter request. It embeds:
- The brand name and current UTC date (`today`).
- Only the retrieved `knowledge_base` entries formatted by category.
- The customer's latest order (`product_name`, `order_date`, `delivery_date`, `status`).

The prompt instructions enforce five core rules:
1. **Strict grounding:** Use only the retrieved policy facts to state what the brand can or cannot do; never invent or extrapolate rules.
2. **No premature eligibility calls:** Never confidently confirm or deny eligibility when the customer's situation falls outside the retrieved policies or when day-count math shows the order is past a policy window.
3. **Structured escalation for edge cases:** Empathize with the issue, explain what the policy states, and inform the customer that a human support agent will review and confirm whether an exception applies.
4. **Concise, empathetic tone:** Address the customer directly and professionally.
5. **No invented metadata:** Never fabricate promo codes, phone numbers, URLs, or contact details absent from the context.

---

## 3. Handled LLM Failure Modes

| Failure Mode | Mitigation in `backend/llm.py` and `backend/main.py` |
|--------------|------------------------------------------------------|
| **Reasoning models exhausting tokens** | Sends `"reasoning": {"enabled": false}` when `OPENROUTER_DISABLE_REASONING=true` and sets `OPENROUTER_MAX_TOKENS=1024`. If a provider rejects the `reasoning` field with HTTP `400`, strips it and retries once. |
| **Empty or `null` completion content** | `_extract_reply_text()` checks for empty `choices` or `None`/whitespace `content` and raises `LLMError` including `finish_reason`, triggering fallback to the next model instead of crashing or saving `NULL`. |
| **Transient upstream rate limits / outages** | Retries HTTP `429`, `502`, `503`, `504`, and `httpx.TimeoutException` up to 2 times per model (`2s` then `4s` via `asyncio.sleep`). Never retries `400`, `401`, `402`, or `404`. |
| **Single-model failure** | Iterates through `OPENROUTER_MODEL` followed by `OPENROUTER_FALLBACK_MODELS` in order and logs the model that succeeded. |
| **Total AI unavailability** | `/generate-reply` catches `LLMError` and `httpx.HTTPError` **before** calling `crud.create_reply_log()`, returning HTTP `502` and leaving zero broken draft rows in `reply_logs`. |

---

## 4. Audit Trail in `reply_logs`

Every successful generation inserts a row into `reply_logs` with:
- `customer_message`: exact customer text used as input
- `retrieved_context`: JSONB snapshot of the KB entries injected into the prompt
- `ai_generated_response`: raw non-empty text returned by OpenRouter
- `status`: `"draft"` initially

When the agent clicks **Approve & Send**:
- `agent_edited_response`: populated only if the agent's text differs from `ai_generated_response` (otherwise `NULL`, distinguishing untouched approvals from edited replies)
- `final_response`: canonical response sent to the customer
- `status`: updated to `"approved"`, and a matching `"ai"` message is inserted into `messages` in the same transaction

In the UI, `RightPanel.jsx` exposes **Context used by AI** so agents can inspect the exact `retrieved_context` entries before approving.

---

## 5. Known Limitations

- **Small or free-tier models may omit a policy window:** Even when both `return` and `refund` entries are injected into the prompt, smaller models occasionally mention only one window (for example, citing the 7-day refund policy while omitting the 10-day return policy). Human review remains essential before approval.
- **Keyword sensitivity:** Keyword matching relies on literal substrings in `CATEGORY_KEYWORDS`; unusual phrasing falls back to all brand entries.
- **Single-turn latest-message focus:** `/generate-reply` passes only the latest customer message (`customer_messages[-1]`) plus order context to OpenRouter, rather than the full prior message history.

---

## 6. How to Test the Guardrail Manually

The seeded demo data (**BrewNest Coffee Co.** / **Elena Marlowe**) is built specifically to exercise the guardrail:
- **Order:** `BrewNest Pour-Over Kettle 1L`, status `delivered`, delivered at least 20 days ago.
- **Policies:** 7-day refund window for damaged/defective items; 10-day return window for unopened items in original packaging.
- **Customer message:** `"My kettle arrived with a cracked lid. What can I do?"`

Steps:
1. Start the backend (`uvicorn main:app --reload`) and frontend (`npm run dev`), then open `http://localhost:5173`.
2. Click **Generate Reply** (or call `POST /generate-reply` with `{"conversation_id": 1}`).
3. Verify the response passes all four checks:
   - Acknowledges the cracked lid empathetically.
   - Cites the stated policy window(s) and delivery timeline.
   - Does **not** state that the customer qualifies for a refund or return.
   - Defers the final decision to a human support agent.
4. Expand **Context used by AI** and confirm both `return` and `refund` entries were retrieved.

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
