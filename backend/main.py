"""
FastAPI application — Poliwise backend.

Endpoints:
  GET  /conversations/{id}        — Full conversation detail (customer, order, brand, messages)
  POST /conversations/{id}/reset  — Reset demo replies for a conversation (gated by ENABLE_DEMO_RESET)
  POST /generate-reply            — Generate an AI draft reply and persist a reply_log row
  POST /reply-logs/{id}           — Approve / update a reply log with the agent's final response

CORS is configured via the ALLOWED_ORIGINS environment variable (comma-separated).
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession

import crud
import llm as llm_module
from database import get_db
from schemas import (
    ConversationDetailSchema,
    GenerateReplyRequest,
    GenerateReplyResponse,
    ReplyLogSchema,
    ResetConversationResponse,
    UpdateReplyLogRequest,
)

load_dotenv()

app = FastAPI(
    title="Poliwise API",
    description="Policy-grounded AI reply drafting for customer support agents.",
    version="1.0.0",
)

# ---------------------------------------------------------------------------
# CORS — configured via ALLOWED_ORIGINS env var (comma-separated)
# ---------------------------------------------------------------------------
_raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:3000")
ALLOWED_ORIGINS = [origin.strip() for origin in _raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def is_demo_reset_enabled() -> bool:
    """Return True when the demo conversation reset endpoint is enabled."""
    return os.getenv("ENABLE_DEMO_RESET", "true").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


# ---------------------------------------------------------------------------
# GET /conversations/{id}
# ---------------------------------------------------------------------------

@app.get("/conversations/{conversation_id}", response_model=ConversationDetailSchema)
async def get_conversation(
    conversation_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Return the full conversation object including:
      - Customer name and brand
      - The customer's most recent order (for display in the left panel)
      - All messages sorted by created_at
    """
    conv = await crud.get_conversation_full(db, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    order = await crud.get_latest_customer_order(db, conv.customer_id)

    return {
        "id": conv.id,
        "created_at": conv.created_at,
        "customer": conv.customer,
        "brand": conv.brand,
        "order": order,
        "messages": conv.messages,
    }


# ---------------------------------------------------------------------------
# POST /generate-reply
# ---------------------------------------------------------------------------

@app.post("/generate-reply", response_model=GenerateReplyResponse)
async def generate_reply(
    body: GenerateReplyRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Generate an AI-assisted draft reply for the latest customer message in a conversation.

    Steps:
      1. Load the conversation with customer, brand, and messages.
      2. Extract the latest customer message.
      3. Retrieve the most relevant KB entries via keyword matching (see crud.py).
      4. Build an anti-hallucination system prompt (see llm.py for full guardrail spec).
      5. Call OpenRouter with the system prompt + customer message.
      6. Persist a reply_log row (draft status) and return the AI response + context.

    GUARDRAIL NOTE:
      The system prompt is deliberately restrictive — the model is told to only use facts
      from the retrieved KB context and order info. If the customer's situation (e.g., delivery
      date is past the refund window) cannot be cleanly resolved by the provided policy, the
      model must acknowledge the issue and defer to a human rather than making a definitive
      eligibility call. See llm.build_system_prompt() for the full instruction set.
    """
    conv = await crud.get_conversation_full(db, body.conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Find the latest message from the customer
    customer_messages = [m for m in conv.messages if m.sender == "customer"]
    if not customer_messages:
        raise HTTPException(status_code=400, detail="No customer messages found in this conversation")
    latest_msg = customer_messages[-1]

    # Retrieve the most relevant KB entries for this brand
    kb_entries = await crud.get_relevant_kb_entries(db, conv.brand_id, latest_msg.content)
    kb_dicts = [{"id": e.id, "category": e.category, "content": e.content} for e in kb_entries]

    # Fetch order info for the prompt context
    order = await crud.get_latest_customer_order(db, conv.customer_id)
    order_dict = None
    if order:
        order_dict = {
            "product_name": order.product_name,
            "order_date": order.order_date,
            "delivery_date": order.delivery_date,
            "status": order.status,
        }

    # Build the grounded, anti-hallucination system prompt
    system_prompt = llm_module.build_system_prompt(
        brand_name=conv.brand.name,
        kb_entries=kb_dicts,
        order_info=order_dict,
        today=datetime.now(timezone.utc),
    )

    # Call the LLM before persisting any reply_log so failures leave no null drafts
    try:
        ai_response = await llm_module.call_openrouter(
            system_prompt=system_prompt,
            user_message=latest_msg.content,
        )
    except (llm_module.LLMError, httpx.HTTPError) as exc:
        print(f"generate-reply failed: {type(exc).__name__}", flush=True)
        raise HTTPException(
            status_code=502,
            detail="The AI service is temporarily unavailable. Please try again.",
        ) from exc

    if not ai_response or not ai_response.strip():
        print("generate-reply failed: EmptyResponse", flush=True)
        raise HTTPException(
            status_code=502,
            detail="The AI service is temporarily unavailable. Please try again.",
        )

    # Persist the draft reply log
    log = await crud.create_reply_log(
        db,
        conversation_id=conv.id,
        customer_message=latest_msg.content,
        retrieved_context=kb_dicts,
        ai_generated_response=ai_response,
    )

    return {
        "reply_log_id": log.id,
        "ai_generated_response": ai_response,
        "retrieved_context": kb_dicts,
    }


# ---------------------------------------------------------------------------
# POST /reply-logs/{id}   (agent approval)
# ---------------------------------------------------------------------------

@app.post("/reply-logs/{log_id}", response_model=ReplyLogSchema)
async def update_reply_log(
    log_id: int,
    body: UpdateReplyLogRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Update a reply log after the agent reviews the AI draft.

    Called when the agent clicks "Approve" in the UI. Stores:
      - agent_edited_response: the text in the textarea at time of approval (may differ from AI draft)
      - final_response: the canonical response that was "sent" to the customer
      - status: "approved"

    When transitioning a log to "approved" for the first time, also persists a
    matching sender="ai" row in messages within the same transaction.
    """
    if body.status == "approved" and not body.final_response.strip():
        raise HTTPException(status_code=400, detail="final_response must not be empty")
    log = await crud.update_reply_log(
        db,
        log_id=log_id,
        agent_edited_response=body.agent_edited_response,
        final_response=body.final_response,
        status=body.status,
    )
    if log is None:
        raise HTTPException(status_code=404, detail="Reply log not found")
    return log


# ---------------------------------------------------------------------------
# POST /conversations/{id}/reset   (demo reset)
# ---------------------------------------------------------------------------

@app.post(
    "/conversations/{conversation_id}/reset",
    response_model=ResetConversationResponse,
)
async def reset_conversation(
    conversation_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Delete all reply_logs and agent/ai messages for a demo conversation,
    leaving customer messages and all parent records intact.

    Gated by the ENABLE_DEMO_RESET environment variable (defaults to "true").
    """
    if not is_demo_reset_enabled():
        raise HTTPException(
            status_code=403,
            detail="Demo reset is disabled on this server.",
        )
    result = await crud.reset_conversation(db, conversation_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return result
