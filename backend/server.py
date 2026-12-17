"""uRezource API entrypoint."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core import db, CORS_ORIGINS
from routes import auth, verify, iap, guides, catalog, listings

app = FastAPI(title="uRezource API")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
for r in (auth, verify, iap, guides, catalog, listings):
    app.include_router(r.router, prefix="/api")


@app.on_event("startup")
async def startup():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.password_resets.create_index("token_hash")
    await db.push_tokens.create_index("user_id")
    await db.signup_codes.create_index("user_id", unique=True)
    await db.institutions.create_index("name", unique=True)
    await db.categories.create_index("slug", unique=True)
    await db.listings.create_index([("status", 1), ("created_at", -1)])
    await db.listings.create_index("id", unique=True)
    await db.listings.create_index("provider_id")
    await db.favorites.create_index([("user_id", 1), ("listing_id", 1)], unique=True)
    await db.guides.create_index([("status", 1), ("created_at", -1)])
    await db.guides.create_index("id", unique=True)
    await db.guide_purchases.create_index([("user_id", 1), ("guide_id", 1)])
    await db.pro_reads.create_index([("guide_id", 1), ("reader_id", 1), ("month", 1)], unique=True)
    await db.author_earnings.create_index([("kind", 1), ("month", 1)])
    await catalog.seed_catalog()


@app.get("/api/health")
async def health():
    return {"ok": True}
