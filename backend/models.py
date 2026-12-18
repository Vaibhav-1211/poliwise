"""
SQLAlchemy ORM models for Poliwise.

Tables:
  brands           — brand accounts (e.g. BrewNest Coffee Co.)
  knowledge_base   — brand-specific policy snippets by category
  customers        — customers associated with a brand
  orders           — customer orders
  conversations    — support conversation threads
  messages         — individual messages within a conversation
  reply_logs       — audit trail for every AI-generated reply draft
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Brand(Base):
    __tablename__ = "brands"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)

    knowledge_base = relationship("KnowledgeBase", back_populates="brand")
    customers = relationship("Customer", back_populates="brand")
    conversations = relationship("Conversation", back_populates="brand")


class KnowledgeBase(Base):
    __tablename__ = "knowledge_base"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    brand_id = Column(BigInteger, ForeignKey("brands.id"), nullable=False)
    # category: return | refund | shipping | cancellation
    category = Column(String(100), nullable=False)
    content = Column(Text, nullable=False)

    brand = relationship("Brand", back_populates="knowledge_base")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    brand_id = Column(BigInteger, ForeignKey("brands.id"), nullable=False)

    brand = relationship("Brand", back_populates="customers")
    orders = relationship("Order", back_populates="customer")
    conversations = relationship("Conversation", back_populates="customer")


class Order(Base):
    __tablename__ = "orders"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    customer_id = Column(BigInteger, ForeignKey("customers.id"), nullable=False)
    product_name = Column(String(255), nullable=False)
    order_date = Column(DateTime(timezone=True), nullable=False)
    delivery_date = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(100), nullable=False)  # e.g. "delivered"

    customer = relationship("Customer", back_populates="orders")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    customer_id = Column(BigInteger, ForeignKey("customers.id"), nullable=False)
    brand_id = Column(BigInteger, ForeignKey("brands.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    customer = relationship("Customer", back_populates="conversations")
    brand = relationship("Brand", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", order_by="Message.created_at")
    reply_logs = relationship("ReplyLog", back_populates="conversation")


class Message(Base):
    __tablename__ = "messages"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id = Column(BigInteger, ForeignKey("conversations.id"), nullable=False)
    # sender: customer | agent | ai
    sender = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    conversation = relationship("Conversation", back_populates="messages")


class ReplyLog(Base):
    __tablename__ = "reply_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id = Column(BigInteger, ForeignKey("conversations.id"), nullable=False)
    customer_message = Column(Text, nullable=False)
    # retrieved_context stores the list of KB entries used as JSON
    retrieved_context = Column(JSONB, nullable=True)
    ai_generated_response = Column(Text, nullable=True)
    # Populated when the agent edits the draft before approving
    agent_edited_response = Column(Text, nullable=True)
    # The final version sent to the customer (agent-edited or original AI response)
    final_response = Column(Text, nullable=True)
    # status: draft | approved
    status = Column(String(50), nullable=False, default="draft")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    conversation = relationship("Conversation", back_populates="reply_logs")
