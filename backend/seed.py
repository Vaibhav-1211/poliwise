"""
Seed script — populates the database with mock data for local development.

Run with:
  python seed.py          # idempotent (safe to re-run)
  python seed.py --reset  # wipe all 7 tables and reseed from scratch

Data created:
  - Brand: BrewNest Coffee Co.
  - KB entries: return, refund, shipping, cancellation policies
  - Customer: Elena Marlowe (linked to BrewNest Coffee Co.)
  - Order: Elena's BrewNest Pour-Over Kettle 1L (delivered 20 days ago, status "delivered")
  - Conversation: 1 thread for Elena
  - Message: Elena's initial cracked lid complaint

NOTE: This script is idempotent via "INSERT ... ON CONFLICT DO NOTHING" style logic —
it checks for existing records before inserting so it's safe to run multiple times.
"""

import argparse
import asyncio
import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]

# echo=False: suppress verbose SQL output; set to True temporarily if you need to debug queries
engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def seed(reset: bool = False):
    # Import here so we can reuse models without circular import issues
    from models import Base, Brand, Conversation, Customer, KnowledgeBase, Message, Order, ReplyLog

    async with engine.begin() as conn:
        # Create all tables if they don't exist yet
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        if reset:
            reset_models = [
                ReplyLog,
                Message,
                Conversation,
                Order,
                Customer,
                KnowledgeBase,
                Brand,
            ]
            table_names = ", ".join(m.__tablename__ for m in reset_models)
            print(
                f"WARNING: --reset will DELETE ALL DATA from these tables: {table_names}."
            )
            for model in reset_models:
                await db.execute(delete(model))
                seq_table = model.__tablename__
                await db.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{seq_table}', 'id'), 1, false)"
                    )
                )
            await db.flush()
            print("Cleared all rows and reset ID sequences.")

        # ------------------------------------------------------------------ Brand
        result = await db.execute(select(Brand).where(Brand.name == "BrewNest Coffee Co."))
        brand = result.scalar_one_or_none()
        if brand is None:
            brand = Brand(name="BrewNest Coffee Co.")
            db.add(brand)
            await db.flush()
            print(f"Created brand: {brand.name} (id={brand.id})")
        else:
            print(f"Brand already exists: {brand.name} (id={brand.id})")

        # ------------------------------------------------------------------ Knowledge Base
        kb_entries = [
            {
                "category": "return",
                "content": "Unopened items can be returned within 10 days of delivery in their original packaging.",
            },
            {
                "category": "refund",
                "content": "Refunds are only permitted within 7 days of delivery for damaged or defective items.",
            },
            {
                "category": "shipping",
                "content": "Orders are dispatched within 1 business day. Standard shipping takes 4-6 business days, and express shipping takes 1-2 business days.",
            },
            {
                "category": "cancellation",
                "content": "Orders can be cancelled within 12 hours of placement, as long as dispatch has not started.",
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
            select(Customer).where(Customer.name == "Elena Marlowe", Customer.brand_id == brand.id)
        )
        customer = result.scalar_one_or_none()
        if customer is None:
            customer = Customer(name="Elena Marlowe", brand_id=brand.id)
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
                product_name="BrewNest Pour-Over Kettle 1L",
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
                content="My kettle arrived with a cracked lid. What can I do?",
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


def main():
    parser = argparse.ArgumentParser(
        description="Seed Poliwise demo data (idempotent by default)."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete all rows from reply_logs, messages, conversations, orders, customers, knowledge_base, and brands before reseeding.",
    )
    args = parser.parse_args()
    asyncio.run(seed(reset=args.reset))


if __name__ == "__main__":
    main()
