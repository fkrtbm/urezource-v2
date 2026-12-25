"""Auth: email/password, password reset (web link), profile, account deletion."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from core import (
    db, pw, logger, now, as_utc, make_id, make_token, strip_id, get_current_user, rate_limit, client_key,
    rl_check, rl_hit, PUBLIC_APP_URL,
)
from models import (
    SignupIn, LoginIn, ProfileUpdateIn, ForgotPasswordIn, ResetPasswordIn, ChangePasswordIn, DeleteAccountIn,
)
from services import send_email, password_reset_email

router = APIRouter(prefix="/auth", tags=["auth"])

RESET_TTL_MINUTES = 30
RESET_RESEND_SECONDS = 60


def _new_user_doc(*, email: str, display_name: str, role_mode: str, hashed_password: str) -> dict:
    return {
        "id": make_id(), "email": email, "hashed_password": hashed_password,
        "display_name": display_name, "role": "user", "role_mode": role_mode,
        "institution_id": None, "institution_name": None, "bio": "", "avatar_url": None, "theme": "system",
        "created_at": now(), "verified_school": False, "school_email": email, "contact_verified": False,
        "notify_bookings": True, "notify_messages": True, "notify_marketing": False,
        "notify_guides": True, "notify_receipts": True,
        "auth_providers": ["password"], "token_version": 0,
    }


def _auth_response(user: dict) -> dict:
    return {"access_token": make_token(user), "user": strip_id(dict(user))}


def _assert_active(user: Optional[dict]):
    if user and user.get("status") == "deleted":
        raise HTTPException(410, "This account has been deleted")


@router.post("/signup", dependencies=[rate_limit(30, 60)])
async def signup(body: SignupIn):
    if not body.age_confirmed:
        raise HTTPException(400, "You must confirm you are 18 or older to use uRezource")
    email = body.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(409, "Email already registered")
    doc = _new_user_doc(email=email, display_name=body.display_name.strip(), role_mode=body.role_mode,
                        hashed_password=pw.hash(body.password))
    await db.users.insert_one(doc)
    return _auth_response(doc)


@router.post("/login")
async def login(body: LoginIn, request: Request):
    """10 FAILED attempts per IP+email per 5 minutes; successful logins don't count.

    If the user turned on two-factor sign-in, the password alone does not sign them in: they get a challenge
    and finish at /auth/2fa/verify."""
    email = body.email.lower().strip()
    key = client_key(request, email)
    rl_check(key, 10, 300)
    user = await db.users.find_one({"email": email})
    _assert_active(user)
    if not user or not user.get("hashed_password") or not pw.verify(body.password, user["hashed_password"]):
        rl_hit(key)
        raise HTTPException(401, "Incorrect email or password")
    if user.get("twofa_enabled") and user.get("twofa_methods"):
        from routes.twofa import start_challenge  # imported here: twofa imports this module
        return await start_challenge(user)
    return _auth_response(user)


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return strip_id(dict(user))


@router.patch("/me")
async def update_me(body: ProfileUpdateIn, user: dict = Depends(get_current_user)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if "skills" in updates:
        updates["skills"] = [s.strip()[:30] for s in updates["skills"] if s.strip()][:5]
    if "display_name" in updates and updates["display_name"] != user.get("display_name"):
        last = user.get("name_changed_at")
        if last and (now() - as_utc(last)).days < 30:
            raise HTTPException(400, "You can change your display name once every 30 days")
        updates["name_changed_at"] = now()
    if "institution_id" in updates:
        inst = await db.institutions.find_one({"id": updates["institution_id"]})
        if not inst:
            raise HTTPException(404, "Institution not found")
        updates["institution_name"] = inst["name"]
    if updates:
        await db.users.update_one({"id": user["id"]}, {"$set": updates})
        if "display_name" in updates:
            await db.listings.update_many({"provider_id": user["id"]}, {"$set": {"provider_name": updates["display_name"]}})
            await db.guides.update_many({"author_id": user["id"]}, {"$set": {"author_name": updates["display_name"]}})
    return strip_id(dict(await db.users.find_one({"id": user["id"]})))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/forgot-password", dependencies=[rate_limit(8, 60)])
async def forgot_password(body: ForgotPasswordIn):
    """Always 200: never reveals whether an email is registered."""
    email = body.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or user.get("status") == "deleted":
        return {"ok": True}
    recent = await db.password_resets.find_one({"user_id": user["id"], "used": False}, sort=[("created_at", -1)])
    if recent and (now() - as_utc(recent["created_at"])).total_seconds() < RESET_RESEND_SECONDS:
        return {"ok": True}
    token = secrets.token_urlsafe(32)
    subject, html = password_reset_email(user["display_name"], f"{PUBLIC_APP_URL.rstrip('/')}/reset-password?token={token}")
    try:
        await send_email(to=email, subject=subject, html=html)
    except Exception as e:
        logger.error(f"password reset email failed for {email}: {e}")
        return {"ok": True}
    await db.password_resets.insert_one({
        "id": make_id(), "user_id": user["id"], "token_hash": _hash_token(token),
        "expires_at": now() + timedelta(minutes=RESET_TTL_MINUTES), "used": False, "created_at": now(),
    })
    return {"ok": True}


@router.post("/reset-password", dependencies=[rate_limit(20, 60)])
async def reset_password(body: ResetPasswordIn):
    rec = await db.password_resets.find_one({"token_hash": _hash_token(body.token)})
    if not rec or rec.get("used"):
        raise HTTPException(400, "This reset link is invalid or has already been used.")
    if as_utc(rec["expires_at"]) < now():
        raise HTTPException(400, "This reset link has expired. Request a new one.")
    user = await db.users.find_one({"id": rec["user_id"]})
    _assert_active(user)
    if not user:
        raise HTTPException(400, "This reset link is invalid.")
    await db.users.update_one({"id": user["id"]}, {
        "$set": {"hashed_password": pw.hash(body.new_password), "password_changed_at": now()},
        "$inc": {"token_version": 1}})
    await db.password_resets.update_many({"user_id": user["id"]}, {"$set": {"used": True}})
    return _auth_response(await db.users.find_one({"id": user["id"]}))


@router.post("/change-password")
async def change_password(body: ChangePasswordIn, user: dict = Depends(get_current_user)):
    if not pw.verify(body.current_password, user["hashed_password"]):
        raise HTTPException(400, "Current password is incorrect")
    if body.current_password == body.new_password:
        raise HTTPException(400, "New password must be different")
    await db.users.update_one({"id": user["id"]}, {
        "$set": {"hashed_password": pw.hash(body.new_password), "password_changed_at": now()},
        "$inc": {"token_version": 1}})
    return _auth_response(await db.users.find_one({"id": user["id"]}))


@router.delete("/me")
async def delete_account(body: DeleteAccountIn, user: dict = Depends(get_current_user)):
    """Soft-delete: anonymize the account, hide listings, drop tokens and favorites."""
    if not pw.verify(body.password, user["hashed_password"]):
        raise HTTPException(400, "Password is incorrect")
    uid = user["id"]
    await db.users.update_one({"id": uid}, {"$set": {
        "status": "deleted", "deleted_at": now(), "display_name": "Deleted user", "hashed_password": None,
        "avatar_url": None, "bio": "", "stripe_account_id": None, "auth_providers": [], "password_changed_at": now(),
    }, "$inc": {"token_version": 1}})
    await db.listings.update_many({"provider_id": uid}, {"$set": {"status": "deleted"}})
    for coll in ("favorites", "guide_bookmarks", "push_tokens", "password_resets", "user_sessions"):
        await db[coll].delete_many({"user_id": uid})
    return {"ok": True}
