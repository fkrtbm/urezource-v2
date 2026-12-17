"""uRezource API entrypoint."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core import db, CORS_ORIGINS
from routes import auth

app = FastAPI(title="uRezource API")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router, prefix="/api")


@app.on_event("startup")
async def ensure_indexes():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.password_resets.create_index("token_hash")
    await db.push_tokens.create_index("user_id")


@app.get("/api/health")
async def health():
    return {"ok": True}
