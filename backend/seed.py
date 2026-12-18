"""
Seed script — populates the database with mock data for local development.

Run with:
  python seed.py

Data created:
  - Brand: HydroFlow Bottles
  - KB entries: return, refund, shipping, cancellation policies
  - Customer: Priya Sharma (linked to HydroFlow)
  - Order: Priya's HydroFlow bottle (delivered 20 days ago, status "delivered")
  - Conversation: 1 thread for Priya
  - Message: Priya's initial broken bottle complaint

NOTE: This script is idempotent via "INSERT ... ON CONFLICT DO NOTHING" style logic —
it checks for existing records before inserting so it's safe to run multiple times.
"""

import asyncio
import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]

# echo=False: suppress verbose SQL output; set to True temporarily if you need to debug queries
engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def seed():
    # Import here so we can reuse models without circular import issues
    from models import Base, Brand, Conversation, Customer, KnowledgeBase, Message, Order

    async with engine.begin() as conn:
        # Create all tables if they don't exist yet
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        # ------------------------------------------------------------------ Brand
        result = await db.execute(select(Brand).where(Brand.name == "HydroFlow Bottles"))
        brand = result.scalar_one_or_none()
        if brand is None:
            brand = Brand(name="HydroFlow Bottles")
            db.add(brand)
            await db.flush()
            print(f"Created brand: {brand.name} (id={brand.id})")
        else:
            print(f"Brand already exists: {brand.name} (id={brand.id})")

        # ------------------------------------------------------------------ Knowledge Base
        kb_entries = [
            {
                "category": "return",
                "content": "Items can be returned within 10 days of delivery if unused and in original packaging.",
            },
            {
                "category": "refund",
                "content": "Refunds are only permitted within 7 days of delivery for damaged or defective items.",
            },
            {
                "category": "shipping",
                "content": "Standard shipping takes 5-7 business days. Express shipping takes 2-3 business days.",
            },
            {
                "category": "cancellation",
                "content": "Orders can be cancelled within 24 hours of placement, before shipping begins.",
            },
        ]

        for entry in kb_entries:
            result = await db.execute(
                select(KnowledgeBase).where(
                    KnowledgeBase.brand_id == brand.id,
                    KnowledgeBase.category == entry["category"],
                )
            )
            existing = result.scalar_one_or_none()
            if existing is None:
                kb = KnowledgeBase(brand_id=brand.id, **entry)
                db.add(kb)
                print(f"  Created KB entry [{entry['category']}]")
            else:
                print(f"  KB entry [{entry['category']}] already exists")

        await db.flush()

        # ------------------------------------------------------------------ Customer
        result = await db.execute(
            select(Customer).where(Customer.name == "Priya Sharma", Customer.brand_id == brand.id)
        )
        customer = result.scalar_one_or_none()
        if customer is None:
            customer = Customer(name="Priya Sharma", brand_id=brand.id)
            db.add(customer)
            await db.flush()
            print(f"Created customer: {customer.name} (id={customer.id})")
        else:
            print(f"Customer already exists: {customer.name} (id={customer.id})")

        # ------------------------------------------------------------------ Order
        # Delivered 20 days ago — intentionally outside the 7-day refund window
        # and outside the 10-day return window, to trigger the guardrail behaviour.
        now = datetime.now(timezone.utc)
        delivery_date = now - timedelta(days=20)
        order_date = delivery_date - timedelta(days=6)  # ordered ~26 days ago

        result = await db.execute(
            select(Order).where(Order.customer_id == customer.id)
        )
        order = result.scalar_one_or_none()
        if order is None:
            order = Order(
                customer_id=customer.id,
                product_name="HydroFlow Pro 1L Bottle",
                order_date=order_date,
                delivery_date=delivery_date,
                status="delivered",
            )
            db.add(order)
            await db.flush()
            print(f"Created order: {order.product_name} (id={order.id})")
        else:
            print(f"Order already exists: {order.product_name} (id={order.id})")

        # ------------------------------------------------------------------ Conversation
        result = await db.execute(
            select(Conversation).where(
                Conversation.customer_id == customer.id,
                Conversation.brand_id == brand.id,
            )
        )
        conv = result.scalar_one_or_none()
        if conv is None:
            conv = Conversation(customer_id=customer.id, brand_id=brand.id)
            db.add(conv)
            await db.flush()
            print(f"Created conversation (id={conv.id})")
        else:
            print(f"Conversation already exists (id={conv.id})")

        # ------------------------------------------------------------------ Message
        result = await db.execute(
            select(Message).where(
                Message.conversation_id == conv.id,
                Message.sender == "customer",
            )
        )
        existing_msg = result.scalar_one_or_none()
        if existing_msg is None:
            msg = Message(
                conversation_id=conv.id,
                sender="customer",
                content="My order was delivered but the bottle is broken. What can I do?",
            )
            db.add(msg)
            print("Created initial customer message")
        else:
            print("Customer message already exists")

        await db.commit()
        print("\n✅ Seed complete!")
        print(f"   Brand id:        {brand.id}")
        print(f"   Customer id:     {customer.id}")
        print(f"   Conversation id: {conv.id}")
        print(f"\n   Start the backend then open: http://localhost:5173")


if __name__ == "__main__":
    asyncio.run(seed())
