"""uRezource API entrypoint."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import pro_sweep
from core import db, CORS_ORIGINS
from routes import (
    auth, signup, twofa, verify, iap, guides, catalog, listings, bookings, payouts, stripe_webhooks, uploads, safety, messages,
    notifications, reviews, profiles, admin, author_payouts, web_checkout, support,
)


async def _indexes() -> None:
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.users.create_index("stripe_account_id", sparse=True)
    await db.users.create_index("stripe_customer_id", sparse=True)
    await db.password_resets.create_index("token_hash")
    await db.twofa_challenges.create_index("id", unique=True)
    await db.twofa_challenges.create_index("expires_at", expireAfterSeconds=0)
    await db.push_tokens.create_index("user_id")
    await db.push_tokens.create_index("token", unique=True)
    await db.signup_codes.create_index("user_id", unique=True)
    await db.school_change_codes.create_index("user_id", unique=True)
    await db.support_tickets.create_index("id", unique=True)
    await db.support_tickets.create_index([("user_id", 1), ("updated_at", -1)])
    await db.support_tickets.create_index([("status", 1), ("updated_at", 1)])
    await db.institutions.create_index("name", unique=True)
    await db.categories.create_index("slug", unique=True)
    await db.listings.create_index([("status", 1), ("created_at", -1)])
    await db.listings.create_index("id", unique=True)
    await db.listings.create_index("provider_id")
    await db.favorites.create_index([("user_id", 1), ("listing_id", 1)], unique=True)
    await db.favorite_providers.create_index([("user_id", 1), ("provider_id", 1)], unique=True)
    await db.guides.create_index([("status", 1), ("created_at", -1)])
    await db.guides.create_index("id", unique=True)
    await db.guide_purchases.create_index([("user_id", 1), ("guide_id", 1)])
    await db.pro_reads.create_index([("guide_id", 1), ("reader_id", 1), ("month", 1)], unique=True)
    await db.author_earnings.create_index([("kind", 1), ("month", 1)])
    await db.author_earnings.create_index([("author_id", 1), ("status", 1)])
    await db.bookings.create_index("id", unique=True)
    await db.bookings.create_index([("customer_id", 1), ("created_at", -1)])
    await db.bookings.create_index([("provider_id", 1), ("created_at", -1)])
    await db.bookings.create_index([("status", 1), ("release_at", 1)])
    await db.bookings.create_index("charge_id", sparse=True)
    await db.blocks.create_index([("blocker_id", 1), ("blocked_id", 1)], unique=True)
    await db.reports.create_index([("status", 1), ("created_at", 1)])
    await db.conversations.create_index("pair_key", unique=True)
    await db.conversations.create_index([("participant_ids", 1), ("last_at", -1)])
    await db.messages.create_index([("conversation_id", 1), ("created_at", -1)])
    await db.notifications.create_index([("user_id", 1), ("created_at", -1)])
    try:   # one review per booking became one review per person per booking
        await db.reviews.drop_index("booking_id_1")
    except Exception:
        pass
    await db.reviews.create_index([("booking_id", 1), ("reviewer_id", 1)], unique=True)
    await db.reviews.create_index([("provider_id", 1), ("created_at", -1)])
    await db.reviews.create_index([("customer_id", 1), ("created_at", -1)], sparse=True)
    await db.reviews.create_index([("status", 1), ("created_at", 1)])


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _indexes()
    await catalog.seed_catalog()
    await admin.ensure_admin()
    task = asyncio.create_task(bookings.maintenance_loop())   # runs in every instance; claims make repeats harmless
    review_task = asyncio.create_task(reviews.reveal_loop())
    pro_task = asyncio.create_task(pro_sweep.sweep_loop())
    yield
    task.cancel()
    review_task.cancel()
    pro_task.cancel()


app = FastAPI(title="uRezource API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
for r in (auth, signup, twofa, verify, iap, guides, catalog, listings, bookings, payouts, stripe_webhooks, uploads, safety, messages,
          notifications, reviews, profiles, admin, author_payouts, web_checkout, support):
    app.include_router(r.router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"ok": True}
