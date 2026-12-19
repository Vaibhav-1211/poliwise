"""
Database query helpers (CRUD operations).

Keeps all SQL logic out of main.py for cleanliness.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models import (
    Brand,
    Conversation,
    Customer,
    KnowledgeBase,
    Message,
    Order,
    ReplyLog,
)


# ---------------------------------------------------------------------------
# Conversation helpers
# ---------------------------------------------------------------------------

async def get_conversation_full(db: AsyncSession, conversation_id: int) -> Optional[Conversation]:
    """
    Load a conversation with all eagerly loaded relationships:
      conversation → customer → brand
                  → brand
                  → messages
    Also resolves the customer's most recent order (by order_date desc).
    """
    result = await db.execute(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(
            selectinload(Conversation.customer).selectinload(Customer.brand),
            selectinload(Conversation.brand),
            selectinload(Conversation.messages),
        )
    )
    return result.scalar_one_or_none()


async def get_latest_customer_order(db: AsyncSession, customer_id: int) -> Optional[Order]:
    """Return the most recently placed order for a customer."""
    result = await db.execute(
        select(Order)
        .where(Order.customer_id == customer_id)
        .order_by(Order.order_date.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


# ---------------------------------------------------------------------------
# Knowledge base helpers
# ---------------------------------------------------------------------------

# Keywords that map message content to KB categories.
# This is an intentionally simple heuristic — replace with vector search for production.
#
# DESIGN NOTE — dual retrieval for damage/defect signals:
#   Words like "broken", "damaged", "defective" indicate a physical product issue, which is
#   simultaneously a return question (can I send it back?) AND a refund question (can I get my
#   money back?). We intentionally list these keywords under BOTH categories so that both KB
#   entries are retrieved and injected into the LLM prompt together.
#
#   This is important for the anti-hallucination guardrail: if the model only sees the return
#   policy but not the refund policy (or vice versa), it may give incomplete guidance. By
#   retrieving both, the model can present the full picture and correctly flag that the
#   customer's situation (e.g. 20 days since delivery) falls outside BOTH policy windows,
#   rather than silently omitting whichever policy it didn't receive.
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    # Damage/defect words appear here AND in "return" — intentional dual retrieval
    "refund": ["refund", "money back", "charge", "payment", "broken", "damaged", "defective"],
    # Damage/defect words appear here AND in "refund" — intentional dual retrieval
    "return": ["return", "broken", "damaged", "defective", "replace", "exchange"],
    "shipping": ["shipping", "delivery", "ship", "track", "transit"],
    "cancellation": ["cancel", "cancellation"],
}


async def get_relevant_kb_entries(
    db: AsyncSession, brand_id: int, message_content: str
) -> list[KnowledgeBase]:
    """
    Retrieve knowledge-base entries relevant to the customer's message via keyword matching.

    Strategy:
      1. Lowercase the message.
      2. For each category, check if any of its keywords appear in the message.
      3. Fetch matching categories for the given brand.

    This is a simple but explainable approach that avoids hallucination risk from
    returning irrelevant context — only what matches is included in the LLM prompt.
    """
    message_lower = message_content.lower()
    matched_categories: list[str] = []

    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in message_lower for kw in keywords):
            matched_categories.append(category)

    if not matched_categories:
        # Fall back: return all entries for the brand so the model at least has some context
        result = await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.brand_id == brand_id)
        )
        return list(result.scalars().all())

    result = await db.execute(
        select(KnowledgeBase).where(
            KnowledgeBase.brand_id == brand_id,
            KnowledgeBase.category.in_(matched_categories),
        )
    )
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Reply log helpers
# ---------------------------------------------------------------------------

async def create_reply_log(
    db: AsyncSession,
    *,
    conversation_id: int,
    customer_message: str,
    retrieved_context: list[dict],
    ai_generated_response: str,
) -> ReplyLog:
    """Persist a new draft reply log row."""
    if not ai_generated_response or not ai_generated_response.strip():
        raise ValueError("ai_generated_response must not be empty or null")
    log = ReplyLog(
        conversation_id=conversation_id,
        customer_message=customer_message,
        retrieved_context=retrieved_context,
        ai_generated_response=ai_generated_response,
        status="draft",
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)
    return log


async def update_reply_log(
    db: AsyncSession,
    *,
    log_id: int,
    agent_edited_response: Optional[str],
    final_response: str,
    status: str,
) -> Optional[ReplyLog]:
    """Update an existing reply log and persist the approved AI message once."""
    result = await db.execute(select(ReplyLog).where(ReplyLog.id == log_id))
    log = result.scalar_one_or_none()
    if log is None:
        return None
    was_approved = log.status == "approved"
    log.agent_edited_response = agent_edited_response
    log.final_response = final_response
    log.status = status
    if status == "approved" and not was_approved:
        db.add(
            Message(
                conversation_id=log.conversation_id,
                sender="ai",
                content=final_response,
            )
        )
    await db.commit()
    await db.refresh(log)
    return log


async def reset_conversation(
    db: AsyncSession, conversation_id: int
) -> Optional[dict[str, int]]:
    """
    Delete all reply_logs and agent/ai messages for a conversation in one transaction.
    Preserves all customer messages and parent records (brand, customer, order, KB, conversation).
    Returns None if the conversation does not exist.
    """
    exists = await db.execute(
        select(Conversation.id).where(Conversation.id == conversation_id)
    )
    if exists.scalar_one_or_none() is None:
        return None

    rl_result = await db.execute(
        delete(ReplyLog).where(ReplyLog.conversation_id == conversation_id)
    )
    msg_result = await db.execute(
        delete(Message).where(
            Message.conversation_id == conversation_id,
            Message.sender.in_(("agent", "ai")),
        )
    )
    await db.commit()
    return {
        "deleted_reply_logs": rl_result.rowcount or 0,
        "deleted_messages": msg_result.rowcount or 0,
    }
