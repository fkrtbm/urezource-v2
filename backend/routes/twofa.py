"""Two-factor sign-in (opt-in): email code, authenticator app (TOTP) and one-time recovery codes.

Users who never turn 2FA on are not affected: login only asks for a second step when `twofa_enabled` is set.
SMS codes are added in a later phase.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Literal

import pyotp
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import db, pw, now, as_utc, make_id, get_current_user, rate_limit
from services import send_email
from routes.auth import _auth_response, _assert_active

router = APIRouter(prefix="/auth/2fa", tags=["2fa"])

CHALLENGE_TTL = timedelta(minutes=10)
CODE_TTL = timedelta(minutes=10)
RESEND_SECONDS = 30
MAX_ATTEMPTS = 5
RECOVERY_COUNT = 8


def _h(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _six_digits() -> str:
    return f"{secrets.randbelow(10 ** 6):06d}"


def _norm_recovery(code: str) -> str:
    return code.strip().lower().replace("-", "").replace(" ", "")


def _new_recovery_codes() -> tuple[list[str], list[str]]:
    plain = [secrets.token_hex(4) for _ in range(RECOVERY_COUNT)]
    shown = [f"{c[:4]}-{c[4:]}" for c in plain]
    return shown, [_h(c) for c in plain]


async def _send_code_email(user: dict, code: str) -> None:
    html = (f"<p>Hi {user.get('display_name', '')},</p><p>Your uRezource security code is "
            f"<b style='font-size:22px;letter-spacing:3px'>{code}</b>.</p>"
            "<p>It expires in 10 minutes. If you did not try to sign in, change your password.</p>")
    await send_email(to=user["email"], subject="Your uRezource security code", html=html)


async def start_challenge(user: dict) -> dict:
    """Called by login after the password is correct and the user has 2FA on."""
    doc = {"id": make_id(), "user_id": user["id"], "attempts": 0, "created_at": now(),
           "expires_at": now() + CHALLENGE_TTL}
    await db.twofa_challenges.insert_one(doc)
    return {"mfa_required": True, "challenge_id": doc["id"], "methods": [*(user.get("twofa_methods") or []), "recovery"]}


async def _challenge(challenge_id: str) -> dict:
    ch = await db.twofa_challenges.find_one({"id": challenge_id})
    if not ch or as_utc(ch["expires_at"]) < now():
        raise HTTPException(400, "This sign-in expired. Please log in again.")
    return ch


class SendIn(BaseModel):
    challenge_id: str
    method: Literal["email"] = "email"


class VerifyIn(BaseModel):
    challenge_id: str
    method: Literal["email", "totp", "recovery"]
    code: str = Field(min_length=4, max_length=20)


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class PasswordIn(BaseModel):
    password: str


@router.post("/send", dependencies=[rate_limit(20, 60)])
async def send_login_code(body: SendIn):
    ch = await _challenge(body.challenge_id)
    user = await db.users.find_one({"id": ch["user_id"]})
    _assert_active(user)
    if not user or "email" not in (user.get("twofa_methods") or []):
        raise HTTPException(400, "Email codes are not turned on for this account")
    last = ch.get("email_sent_at")
    if last and (now() - as_utc(last)).total_seconds() < RESEND_SECONDS:
        raise HTTPException(429, "Please wait a few seconds before asking for another code")
    code = _six_digits()
    await _send_code_email(user, code)
    await db.twofa_challenges.update_one({"id": ch["id"]}, {"$set": {
        "email_code_hash": _h(code), "email_code_expires": now() + CODE_TTL, "email_sent_at": now()}})
    return {"ok": True}


@router.post("/verify", dependencies=[rate_limit(30, 60)])
async def verify_login(body: VerifyIn):
    ch = await _challenge(body.challenge_id)
    if ch.get("attempts", 0) >= MAX_ATTEMPTS:
        await db.twofa_challenges.delete_one({"id": ch["id"]})
        raise HTTPException(429, "Too many wrong codes. Please log in again.")
    await db.twofa_challenges.update_one({"id": ch["id"]}, {"$inc": {"attempts": 1}})
    user = await db.users.find_one({"id": ch["user_id"]})
    _assert_active(user)
    if not user:
        raise HTTPException(400, "This sign-in is no longer valid")
    methods = user.get("twofa_methods") or []
    code = body.code.strip()
    ok = False
    if body.method == "email" and "email" in methods:
        exp = ch.get("email_code_expires")
        ok = bool(exp and as_utc(exp) > now() and ch.get("email_code_hash") == _h(code))
    elif body.method == "totp" and "totp" in methods and user.get("totp_secret"):
        ok = pyotp.TOTP(user["totp_secret"]).verify(code, valid_window=1)
    elif body.method == "recovery":
        digest = _h(_norm_recovery(code))
        if digest in (user.get("recovery_hashes") or []):
            await db.users.update_one({"id": user["id"]}, {"$pull": {"recovery_hashes": digest}})
            ok = True
    if not ok:
        raise HTTPException(401, "That code is not correct")
    await db.twofa_challenges.delete_one({"id": ch["id"]})
    return _auth_response(user)


@router.get("/status")
async def status(user: dict = Depends(get_current_user)):
    return {"enabled": bool(user.get("twofa_enabled")), "methods": user.get("twofa_methods") or [],
            "recovery_remaining": len(user.get("recovery_hashes") or [])}


async def _turn_on(user: dict, method: str, extra: dict | None = None) -> dict:
    methods = sorted({*(user.get("twofa_methods") or []), method})
    updates = {"twofa_methods": methods, "twofa_enabled": True, **(extra or {})}
    shown: list[str] = []
    if not user.get("recovery_hashes"):
        shown, hashes = _new_recovery_codes()
        updates["recovery_hashes"] = hashes
    await db.users.update_one({"id": user["id"]}, {"$set": updates})
    return {"ok": True, "methods": methods, "recovery_codes": shown}


@router.post("/totp/setup", dependencies=[rate_limit(10, 60)])
async def totp_setup(user: dict = Depends(get_current_user)):
    secret = pyotp.random_base32()
    await db.users.update_one({"id": user["id"]}, {"$set": {"totp_pending_secret": secret}})
    uri = pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name="uRezource")
    return {"secret": secret, "otpauth_url": uri}


@router.post("/totp/confirm", dependencies=[rate_limit(10, 60)])
async def totp_confirm(body: CodeIn, user: dict = Depends(get_current_user)):
    pending = user.get("totp_pending_secret")
    if not pending or not pyotp.TOTP(pending).verify(body.code, valid_window=1):
        raise HTTPException(400, "That code is not correct. Check the time on your phone and try again.")
    await db.users.update_one({"id": user["id"]}, {"$unset": {"totp_pending_secret": ""}})
    return await _turn_on(user, "totp", {"totp_secret": pending})


@router.post("/email/enable", dependencies=[rate_limit(5, 60)])
async def email_enable(user: dict = Depends(get_current_user)):
    code = _six_digits()
    await _send_code_email(user, code)
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "twofa_email_pending": {"hash": _h(code), "expires": now() + CODE_TTL}}})
    return {"ok": True}


@router.post("/email/confirm", dependencies=[rate_limit(10, 60)])
async def email_confirm(body: CodeIn, user: dict = Depends(get_current_user)):
    pend = user.get("twofa_email_pending")
    if not pend or as_utc(pend["expires"]) < now() or pend["hash"] != _h(body.code):
        raise HTTPException(400, "That code is not correct or has expired")
    await db.users.update_one({"id": user["id"]}, {"$unset": {"twofa_email_pending": ""}})
    return await _turn_on(user, "email")


@router.post("/recovery/regenerate", dependencies=[rate_limit(5, 60)])
async def regenerate(body: PasswordIn, user: dict = Depends(get_current_user)):
    if not user.get("twofa_enabled"):
        raise HTTPException(400, "Turn on two-factor sign-in first")
    if not pw.verify(body.password, user["hashed_password"]):
        raise HTTPException(400, "Password is incorrect")
    shown, hashes = _new_recovery_codes()
    await db.users.update_one({"id": user["id"]}, {"$set": {"recovery_hashes": hashes}})
    return {"recovery_codes": shown}


@router.post("/disable", dependencies=[rate_limit(5, 60)])
async def disable(body: PasswordIn, user: dict = Depends(get_current_user)):
    if not pw.verify(body.password, user["hashed_password"]):
        raise HTTPException(400, "Password is incorrect")
    await db.users.update_one({"id": user["id"]}, {
        "$set": {"twofa_enabled": False, "twofa_methods": [], "recovery_hashes": []},
        "$unset": {"totp_secret": "", "totp_pending_secret": "", "twofa_email_pending": ""}})
    return {"ok": True}
