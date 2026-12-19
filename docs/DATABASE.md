# Database Schema

Poliwise uses PostgreSQL via async SQLAlchemy (`asyncpg`) with seven tables defined in [`backend/models.py`](../backend/models.py). Row Level Security (RLS) is enabled on all 7 tables in Supabase with no policies, locking out the Data API (`anon` key); the FastAPI backend connects directly as the `postgres` role.

---

## Entity-Relationship Diagram

```mermaid
erDiagram
    brands ||--o{ knowledge_base : "has policies"
    brands ||--o{ customers : "has customers"
    brands ||--o{ conversations : "owns threads"
    customers ||--o{ orders : "places"
    customers ||--o{ conversations : "starts"
    conversations ||--o{ messages : "contains"
    conversations ||--o{ reply_logs : "audits"

    brands {
        bigint id PK
        varchar name
    }

    knowledge_base {
        bigint id PK
        bigint brand_id FK
        varchar category
        text content
    }

    customers {
        bigint id PK
        varchar name
        bigint brand_id FK
    }

    orders {
        bigint id PK
        bigint customer_id FK
        varchar product_name
        timestamptz order_date
        timestamptz delivery_date
        varchar status
    }

    conversations {
        bigint id PK
        bigint customer_id FK
        bigint brand_id FK
        timestamptz created_at
    }

    messages {
        bigint id PK
        bigint conversation_id FK
        varchar sender
        text content
        timestamptz created_at
    }

    reply_logs {
        bigint id PK
        bigint conversation_id FK
        text customer_message
        jsonb retrieved_context
        text ai_generated_response
        text agent_edited_response
        text final_response
        varchar status
        timestamptz created_at
    }
```

---

## Table Definitions

### 1. `brands`
| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BigInteger` | PK, autoincrement | |
| `name` | `String(255)` | `NOT NULL` | Brand display name (e.g. `BrewNest Coffee Co.`) |

### 2. `knowledge_base`
| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BigInteger` | PK, autoincrement | |
| `brand_id` | `BigInteger` | FK -> `brands.id`, `NOT NULL` | Owning brand |
| `category` | `String(100)` | `NOT NULL` | Expected values: `return`, `refund`, `shipping`, `cancellation` |
| `content` | `Text` | `NOT NULL` | Policy snippet injected into the LLM prompt |

### 3. `customers`
| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BigInteger` | PK, autoincrement | |
| `name` | `String(255)` | `NOT NULL` | Customer display name |
| `brand_id` | `BigInteger` | FK -> `brands.id`, `NOT NULL` | Associated brand |

### 4. `orders`
| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BigInteger` | PK, autoincrement | |
| `customer_id` | `BigInteger` | FK -> `customers.id`, `NOT NULL` | Placing customer |
| `product_name` | `String(255)` | `NOT NULL` | Purchased item name |
| `order_date` | `DateTime(timezone=True)` | `NOT NULL` | Order timestamp |
| `delivery_date` | `DateTime(timezone=True)` | Nullable | Delivery timestamp (`NULL` if not yet delivered) |
| `status` | `String(100)` | `NOT NULL` | Order status (e.g. `"delivered"`) |

### 5. `conversations`
| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BigInteger` | PK, autoincrement | |
| `customer_id` | `BigInteger` | FK -> `customers.id`, `NOT NULL` | Customer in thread |
| `brand_id` | `BigInteger` | FK -> `brands.id`, `NOT NULL` | Brand in thread |
| `created_at` | `DateTime(timezone=True)` | `server_default=now()` | Thread creation timestamp |

### 6. `messages`
| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BigInteger` | PK, autoincrement | |
| `conversation_id` | `BigInteger` | FK -> `conversations.id`, `NOT NULL` | Parent conversation |
| `sender` | `String(50)` | `NOT NULL` | `customer`, `agent`, or `ai` |
| `content` | `Text` | `NOT NULL` | Message body |
| `created_at` | `DateTime(timezone=True)` | `server_default=now()` | Ordered ascending when loading conversation |

### 7. `reply_logs`
| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BigInteger` | PK, autoincrement | |
| `conversation_id` | `BigInteger` | FK -> `conversations.id`, `NOT NULL` | Parent conversation |
| `customer_message` | `Text` | `NOT NULL` | Latest customer message used for generation |
| `retrieved_context` | `JSONB` | Nullable | Array of `{id, category, content}` objects injected into prompt |
| `ai_generated_response` | `Text` | Nullable (guarded in app code) | Raw text returned by OpenRouter; never saved `NULL` by `crud.create_reply_log` |
| `agent_edited_response` | `Text` | Nullable | Edited text on approval (`NULL` if approved unchanged) |
| `final_response` | `Text` | Nullable | Final canonical reply sent to the customer |
| `status` | `String(50)` | `NOT NULL`, default `"draft"` | `draft` or `approved` |
| `created_at` | `DateTime(timezone=True)` | `server_default=now()` | Log creation timestamp |

---

## Seed Script Behavior (`backend/seed.py`)

Running `python seed.py` calls `Base.metadata.create_all` and inserts the demo dataset:
- **Brand:** `BrewNest Coffee Co.`
- **Knowledge Base:** 4 policy rows (`return`: 10-day window, `refund`: 7-day window, `shipping`: dispatched within 1 business day; 4–6 / 1–2 business days, `cancellation`: 12-hour window before dispatch)
- **Customer:** `Elena Marlowe`
- **Order:** `BrewNest Pour-Over Kettle 1L`, status `delivered`
- **Conversation + Message:** 1 thread with Elena's cracked-lid message

### Important Notes on Idempotency, Reset, and Dates
- **Idempotent:** `seed.py` checks whether each record already exists before inserting, so re-running it will not duplicate demo rows.
- **Resetting demo data:** Running `python seed.py --reset` wipes all rows from `reply_logs`, `messages`, `conversations`, `orders`, `customers`, `knowledge_base`, and `brands` (in foreign-key-safe order inside one transaction), resets ID sequences, and recreates the fresh demo dataset.
- **Relative delivery date:** When `seed.py` creates the demo order for the **first** time (or after `--reset`), it sets `delivery_date` to `now - 20 days` (and `order_date` to `delivery_date - 6 days`). Because subsequent normal runs find the existing order and skip insertion, the stored `delivery_date` stays anchored to the day the order was created. Run `python seed.py --reset` if you want a fresh "20 days ago" demo timeline.

---

Copyright (c) 2026 Vaibhav Kabira. All rights reserved. This software is proprietary; no permission is granted to use, copy, modify or distribute it without written consent.
