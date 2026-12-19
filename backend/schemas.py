"""
Pydantic schemas for request validation and response serialisation.
"""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Nested read schemas
# ---------------------------------------------------------------------------

class BrandSchema(BaseModel):
    id: int
    name: str

    model_config = {"from_attributes": True}


class OrderSchema(BaseModel):
    id: int
    product_name: str
    order_date: datetime
    delivery_date: Optional[datetime]
    status: str

    model_config = {"from_attributes": True}


class CustomerSchema(BaseModel):
    id: int
    name: str
    brand: BrandSchema

    model_config = {"from_attributes": True}


class MessageSchema(BaseModel):
    id: int
    sender: str  # customer | agent | ai
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Conversation (full detail for GET /conversations/{id})
# ---------------------------------------------------------------------------

class ConversationDetailSchema(BaseModel):
    id: int
    created_at: datetime
    customer: CustomerSchema
    brand: BrandSchema
    order: Optional[OrderSchema]  # first order of the customer, if any
    messages: list[MessageSchema]

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Generate reply
# ---------------------------------------------------------------------------

class GenerateReplyRequest(BaseModel):
    conversation_id: int


class KBEntrySchema(BaseModel):
    id: int
    category: str
    content: str

    model_config = {"from_attributes": True}


class GenerateReplyResponse(BaseModel):
    reply_log_id: int
    ai_generated_response: str
    retrieved_context: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Approve / update reply log
# ---------------------------------------------------------------------------

class UpdateReplyLogRequest(BaseModel):
    agent_edited_response: Optional[str] = None
    final_response: str
    status: str = "approved"


class ReplyLogSchema(BaseModel):
    id: int
    conversation_id: int
    customer_message: str
    retrieved_context: Optional[Any]
    ai_generated_response: Optional[str]
    agent_edited_response: Optional[str]
    final_response: Optional[str]
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Reset demo conversation
# ---------------------------------------------------------------------------

class ResetConversationResponse(BaseModel):
    deleted_reply_logs: int
    deleted_messages: int
