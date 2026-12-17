"""uRezource API entrypoint."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core import db, CORS_ORIGINS
from routes import auth, verify, iap, guides

app = FastAPI(title="uRezource API")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router, prefix="/api")
app.include_router(verify.router, prefix="/api")
app.include_router(iap.router, prefix="/api")
app.include_router(guides.router, prefix="/api")


@app.on_event("startup")
async def ensure_indexes():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.password_resets.create_index("token_hash")
    await db.push_tokens.create_index("user_id")
    await db.signup_codes.create_index("user_id", unique=True)
    await db.guides.create_index([("status", 1), ("created_at", -1)])
    await db.guides.create_index("id", unique=True)
    await db.guide_purchases.create_index([("user_id", 1), ("guide_id", 1)])
    await db.pro_reads.create_index([("guide_id", 1), ("reader_id", 1), ("month", 1)], unique=True)
    await db.author_earnings.create_index([("kind", 1), ("month", 1)])


@app.get("/api/health")
async def health():
    return {"ok": True}
