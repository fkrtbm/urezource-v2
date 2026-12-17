"""Shared config, database handle and auth helpers for the uRezource API."""
from __future__ import annotations

import os
import re
import time
import uuid
import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import jwt
import stripe
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient
from pwdlib import PasswordHash

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ISSUER = os.environ.get("JWT_ISSUER", "urezource-api")
ACCESS_TOKEN_MINUTES = int(os.environ.get("ACCESS_TOKEN_MINUTES", "10080"))
PUBLIC_APP_URL = os.environ.get("PUBLIC_APP_URL", "")
APP_NAME = os.environ.get("APP_NAME", "uRezource")

STRIPE_API_KEY = os.environ.get("STRIPE_API_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
STRIPE_CONFIGURED = bool(STRIPE_API_KEY)
if STRIPE_API_KEY:
    stripe.api_key = STRIPE_API_KEY

RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
EMAIL_FROM = os.environ.get("EMAIL_FROM", "uRezource <no-reply@urezource.ca>")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

R2_ACCOUNT_ID = os.environ.get("R2_ACCOUNT_ID", "")
R2_ACCESS_KEY_ID = os.environ.get("R2_ACCESS_KEY_ID", "")
R2_SECRET_ACCESS_KEY = os.environ.get("R2_SECRET_ACCESS_KEY", "")
R2_BUCKET = os.environ.get("R2_BUCKET", "")
R2_PUBLIC_BASE_URL = os.environ.get("R2_PUBLIC_BASE_URL", "")

CORS_ORIGINS = [o for o in {PUBLIC_APP_URL.rstrip("/"), "http://localhost:3000", "http://localhost:8081",
                            *[x.strip() for x in os.environ.get("CORS_ORIGINS", "").split(",")]} if o]

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

pw = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger("urezource")
logging.basicConfig(level=logging.INFO)


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def make_id() -> str:
    return str(uuid.uuid4())


def make_token(user: dict) -> str:
    """Bumping user.token_version (password change/reset/delete) revokes all older tokens."""
    n = now()
    return jwt.encode(
        {"sub": user["id"], "iss": JWT_ISSUER, "iat": n, "exp": n + timedelta(minutes=ACCESS_TOKEN_MINUTES),
         "ver": int(user.get("token_version", 0))},
        JWT_SECRET, algorithm="HS256",
    )


def strip_id(doc: dict) -> dict:
    if doc is None:
        return doc
    doc.pop("_id", None)
    doc.pop("hashed_password", None)
    return doc


def public_user(u: dict) -> dict:
    """Fields of a user that are safe to show to other users."""
    return {
        "id": u["id"], "display_name": u["display_name"], "avatar_url": u.get("avatar_url"),
        "bio": u.get("bio", ""), "offer": u.get("offer", ""), "skills": u.get("skills") or [], "website": u.get("website", ""),
        "favorites_count": int(u.get("favorites_count", 0)), "institution_id": u.get("institution_id"),
        "institution_name": u.get("institution_name"), "verified_school": bool(u.get("verified_school")),
        "role_mode": u.get("role_mode"), "created_at": u.get("created_at"),
        "order_status": u.get("order_status") if u.get("order_status") in ("open", "closed") else None,
    }


async def get_current_user(request: Request, creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> dict:
    err = HTTPException(status_code=401, detail="Invalid or expired token")
    if not creds:
        raise err
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"], issuer=JWT_ISSUER)
    except jwt.PyJWTError:
        raise err
    uid = payload.get("sub")
    if not uid:
        raise err
    user = await db.users.find_one({"id": uid})
    if not user or user.get("status") == "deleted":
        raise err
    if user.get("status") == "suspended":
        raise HTTPException(status_code=403, detail="Your account is suspended. Contact support@urezource.ca.")
    if int(payload.get("ver", 0)) != int(user.get("token_version", 0)):
        raise err
    if (request.method not in ("GET", "HEAD", "OPTIONS") and user.get("role") != "admin" and not user.get("contact_verified")
            and not request.url.path.startswith(("/api/auth/", "/api/push/", "/api/uploads"))):
        raise HTTPException(status_code=403, detail="Please verify your school email first.")
    return user


async def get_optional_user(request: Request, creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> Optional[dict]:
    if not creds:
        return None
    try:
        return await get_current_user(request, creds)
    except HTTPException:
        return None


def safe_regex(term: str, max_len: int = 64) -> str:
    return re.escape(term.strip()[:max_len])


_rate_buckets: dict[str, list[float]] = defaultdict(list)


def client_key(request: Request, scope: str = "") -> str:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[-1].strip()
    return f"{request.url.path}:{scope}:{ip}"


def rl_check(key: str, limit: int, window_seconds: int) -> None:
    cutoff = time.monotonic() - window_seconds
    _rate_buckets[key] = [t for t in _rate_buckets[key] if t > cutoff]
    if len(_rate_buckets[key]) >= limit:
        raise HTTPException(429, "Too many attempts. Please wait a minute and try again.")


def rl_hit(key: str) -> None:
    _rate_buckets[key].append(time.monotonic())


def rate_limit(limit: int, window_seconds: int):
    async def dep(request: Request):
        key = client_key(request)
        rl_check(key, limit, window_seconds)
        rl_hit(key)
    return Depends(dep)


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    return user
