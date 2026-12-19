# API Reference

The Poliwise backend is a FastAPI service exposing four JSON endpoints. Interactive OpenAPI documentation is served automatically at `GET /docs` (`title: "Poliwise API"`, `version: "1.0.0"`), and the raw schema is available at `GET /openapi.json`.

The production API base URL is shared on request.

- **Interactive docs (local):** `http://localhost:8000/docs`
- **Base URL (local development):** `http://localhost:8000`
- **Production frontend (Vercel):** `https://poliwise.vercel.app`

---

## Endpoints Summary

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/conversations/{conversation_id}` | Fetch conversation metadata, customer, brand, latest order, and messages |
| `POST` | `/generate-reply` | Retrieve relevant KB policies, generate an AI draft, and create a `reply_logs` draft |
| `POST` | `/reply-logs/{log_id}` | Approve a reply log and persist the final `"ai"` message |
| `POST` | `/conversations/{conversation_id}/reset` | Clear `reply_logs` and `"agent"`/`"ai"` messages for a demo conversation |

---

## 1. `GET /conversations/{conversation_id}`

Returns full conversation details (`ConversationDetailSchema`) including the customer's most recently placed order and all messages ordered by `created_at`.

### Path Parameters
- `conversation_id` (`integer`, required): ID of the conversation.

### Example Request
```bash
curl -s http://localhost:8000/conversations/1
```

### Responses

#### `200 OK` (`ConversationDetailSchema`)
```json
{
  "id": 1,
  "created_at": "2026-08-25T18:30:00Z",
  "customer": {
    "id": 1,
    "name": "Elena Marlowe",
    "brand": {
      "id": 1,
      "name": "BrewNest Coffee Co."
    }
  },
  "brand": {
    "id": 1,
    "name": "BrewNest Coffee Co."
  },
  "order": {
    "id": 1,
    "product_name": "BrewNest Pour-Over Kettle 1L",
    "order_date": "2026-07-30T18:30:00Z",
    "delivery_date": "2026-08-05T18:30:00Z",
    "status": "delivered"
  },
  "messages": [
    {
      "id": 1,
      "sender": "customer",
      "content": "My kettle arrived with a cracked lid. What can I do?",
      "created_at": "2026-08-25T18:30:00Z"
    }
  ]
}
```
*Note: `order` is `null` if the customer has no orders; `order.delivery_date` may also be `null`.*

#### `404 Not Found`
```json
{
  "detail": "Conversation not found"
}
```

---

## 2. `POST /generate-reply`

Loads the conversation, finds the latest `sender == "customer"` message, retrieves matching KB entries, builds the grounded system prompt, calls OpenRouter, and persists a `"draft"` row in `reply_logs`.

### Request Body (`GenerateReplyRequest`)
```json
{
  "conversation_id": 1
}
```

### Example Request
```bash
curl -s -X POST http://localhost:8000/generate-reply \
  -H "Content-Type: application/json" \
  -d '{"conversation_id": 1}'
```

### Responses

#### `200 OK` (`GenerateReplyResponse`)
```json
{
  "reply_log_id": 1,
  "ai_generated_response": "I am sorry to hear your BrewNest Pour-Over Kettle 1L arrived with a cracked lid...",
  "retrieved_context": [
    {
      "id": 1,
      "category": "return",
      "content": "Unopened items can be returned within 10 days of delivery in their original packaging."
    },
    {
      "id": 2,
      "category": "refund",
      "content": "Refunds are only permitted within 7 days of delivery for damaged or defective items."
    }
  ]
}
```

#### `400 Bad Request`
Returned if the conversation contains no messages with `sender == "customer"`:
```json
{
  "detail": "No customer messages found in this conversation"
}
```

#### `404 Not Found`
```json
{
  "detail": "Conversation not found"
}
```

#### `502 Bad Gateway`
Returned when OpenRouter fails after retries/fallbacks (`httpx.HTTPError`), returns empty/`null` output (`LLMError`), or produces blank text. No row is written to `reply_logs` on `502`.
```json
{
  "detail": "The AI service is temporarily unavailable. Please try again."
}
```

---

## 3. `POST /reply-logs/{log_id}`

Updates an existing `reply_logs` entry after human review. When `status` is `"approved"` for the first time on that log, also inserts a `Message(sender="ai", content=final_response)` row into `messages` in the same database transaction. Re-approving the same log updates the log fields idempotently without inserting a duplicate message.

### Path Parameters
- `log_id` (`integer`, required): ID of the `reply_logs` row returned by `POST /generate-reply`.

### Request Body (`UpdateReplyLogRequest`)
| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `agent_edited_response` | `string \| null` | `null` | Agent-edited text, or `null` when approved unchanged |
| `final_response` | `string` | required | Canonical reply text sent to the customer |
| `status` | `string` | `"approved"` | Target status (`"approved"`) |

### Example Request
```bash
curl -s -X POST http://localhost:8000/reply-logs/1 \
  -H "Content-Type: application/json" \
  -d '{
    "agent_edited_response": "Edited reply text here.",
    "final_response": "Edited reply text here.",
    "status": "approved"
  }'
```

### Responses

#### `200 OK` (`ReplyLogSchema`)
```json
{
  "id": 1,
  "conversation_id": 1,
  "customer_message": "My kettle arrived with a cracked lid. What can I do?",
  "retrieved_context": [
    {
      "id": 1,
      "category": "return",
      "content": "Unopened items can be returned within 10 days of delivery in their original packaging."
    },
    {
      "id": 2,
      "category": "refund",
      "content": "Refunds are only permitted within 7 days of delivery for damaged or defective items."
    }
  ],
  "ai_generated_response": "I am sorry to hear your BrewNest Pour-Over Kettle 1L arrived with a cracked lid...",
  "agent_edited_response": "Edited reply text here.",
  "final_response": "Edited reply text here.",
  "status": "approved",
  "created_at": "2026-12-18T19:35:00Z"
}
```

#### `400 Bad Request`
Returned when `status == "approved"` and `final_response` is empty or whitespace-only:
```json
{
  "detail": "final_response must not be empty"
}
```

#### `404 Not Found`
```json
{
  "detail": "Reply log not found"
}
```

---

## 4. `POST /conversations/{conversation_id}/reset`

Deletes all `reply_logs` for the conversation and all `messages` with `sender` in `("agent", "ai")` in a single database transaction. Every `"customer"` message and all parent records (`brands`, `customers`, `orders`, `knowledge_base`, `conversations`) are preserved.

Gated by the `ENABLE_DEMO_RESET` environment variable (defaults to `"true"`). When set to `"false"`, returns HTTP `403`.

### Path Parameters
- `conversation_id` (`integer`, required): ID of the conversation to reset.

### Example Request
```bash
curl -s -X POST http://localhost:8000/conversations/1/reset
```

### Responses

#### `200 OK` (`ResetConversationResponse`)
```json
{
  "deleted_reply_logs": 2,
  "deleted_messages": 1
}
```

#### `403 Forbidden`
Returned when `ENABLE_DEMO_RESET` is disabled (`false`, `0`, `no`, `off`):
```json
{
  "detail": "Demo reset is disabled on this server."
}
```

#### `404 Not Found`
```json
{
  "detail": "Conversation not found"
}
```

---

## Validation Errors (`422 Unprocessable Entity`)
FastAPI / Pydantic automatically returns `422` when request bodies or path parameters fail type or missing-field validation.

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
