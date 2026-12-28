"""School-email verification: a 6-digit code sent to the student's school address.

Codes expire after 15 minutes, can be resent after 60 seconds, max 5 sends per hour and 5 wrong tries.
Known school domains get the Verified Student badge at once; unknown ones are allowed and queued for admin review.

Changing school later (/change/start and /change/check) needs a code sent to an email at the NEW school, only works for
recognised school domains, and is limited to once every 30 days.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr

from core import db, logger, now, as_utc, strip_id, get_current_user, rate_limit
from schools import school_domain_status, domain_known
from services import send_email, verification_code_email

router = APIRouter(prefix="/auth/verify", tags=["verify"])
CODE_TTL_MIN, RESEND_SEC, MAX_SENDS_HOUR, MAX_TRIES = 15, 60, 5, 5
SCHOOL_CHANGE_DAYS = 30


class StartIn(BaseModel):
    school_email: EmailStr


class CheckIn(BaseModel):
    code: str


class ChangeCheckIn(BaseModel):
    code: str
    institution_id: str


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def needs_verification(user: dict) -> bool:
    return user.get("role") != "admin" and not user.get("contact_verified")


async def _assert_school_email_free(email: str, user_id: str) -> None:
    if await db.users.find_one({"school_email": email, "contact_verified": True, "id": {"$ne": user_id},
                                "status": {"$ne": "deleted"}}):
        raise HTTPException(409, "That school email is already used by another account")


@router.get("/status")
async def verify_status(user: dict = Depends(get_current_user)):
    rec = await db.signup_codes.find_one({"user_id": user["id"]}) or {}
    last = as_utc(rec["last_sent"]) if rec.get("last_sent") else None
    wait = max(0, RESEND_SEC - int((now() - last).total_seconds())) if last else 0
    return {
        "needs_verification": needs_verification(user),
        "school_email": rec.get("school_email") or user.get("school_email") or user.get("email", ""),
        "code_sent": bool(rec.get("expires_at") and as_utc(rec["expires_at"]) > now()),
        "resend_in": wait,
    }


@router.post("/start", dependencies=[rate_limit(20, 3600)])
async def verify_start(body: StartIn, user: dict = Depends(get_current_user)):
    email = body.school_email.lower().strip()
    school_domain_status(email)
    await _assert_school_email_free(email, user["id"])
    rec = await db.signup_codes.find_one({"user_id": user["id"]}) or {}
    t = now()
    if rec.get("last_sent") and (t - as_utc(rec["last_sent"])).total_seconds() < RESEND_SEC:
        raise HTTPException(429, "Please wait a minute before asking for another code")
    sends = [s for s in rec.get("sends", []) if (t - as_utc(s)).total_seconds() < 3600]
    if len(sends) >= MAX_SENDS_HOUR:
        raise HTTPException(429, "Too many codes requested. Try again in an hour.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    subject, html = verification_code_email(user["display_name"], code)
    try:
        await send_email(to=email, subject=subject, html=html)
    except Exception as e:
        logger.error(f"verification email failed: {e}")
        raise HTTPException(502, "Couldn't send the email. Please try again shortly.")
    await db.signup_codes.update_one({"user_id": user["id"]}, {"$set": {
        "user_id": user["id"], "school_email": email, "code_hash": _hash(code), "attempts": 0,
        "last_sent": t, "sends": sends + [t], "expires_at": t + timedelta(minutes=CODE_TTL_MIN),
    }}, upsert=True)
    return {"ok": True, "sent_to": email, "resend_in": RESEND_SEC}


@router.post("/check")
async def verify_check(body: CheckIn, user: dict = Depends(get_current_user)):
    rec = await db.signup_codes.find_one({"user_id": user["id"]})
    if not rec:
        raise HTTPException(400, "Ask for a code first")
    if rec.get("attempts", 0) >= MAX_TRIES:
        raise HTTPException(429, "Too many wrong tries. Ask for a new code.")
    if as_utc(rec["expires_at"]) < now():
        raise HTTPException(400, "That code has expired. Ask for a new one.")
    code = re.sub(r"\D", "", body.code or "")
    await db.signup_codes.update_one({"user_id": user["id"]}, {"$inc": {"attempts": 1}})
    if len(code) != 6 or not hmac.compare_digest(rec.get("code_hash") or "", _hash(code)):
        raise HTTPException(400, "That code isn't right. Check it and try again.")
    await _assert_school_email_free(rec["school_email"], user["id"])
    known = await domain_known(rec["school_email"])
    sets = {"contact_verified": True, "contact_verified_at": now(), "school_email": rec["school_email"],
            "school_email_verified": True, "school_pending_review": not known}
    if known:
        sets.update(verified_school=True, verified_school_email=rec["school_email"], verified_at=now())
        await db.listings.update_many({"provider_id": user["id"]}, {"$set": {"provider_verified": True}})
    await db.users.update_one({"id": user["id"]}, {"$set": sets})
    await db.signup_codes.delete_one({"user_id": user["id"]})
    u = strip_id(dict(await db.users.find_one({"id": user["id"]})))
    u["needs_verification"] = False
    return u


def _assert_can_change_school(user: dict) -> None:
    if needs_verification(user):
        raise HTTPException(409, "Verify your school email first")
    last = user.get("school_changed_at")
    if last and (now() - as_utc(last)).days < SCHOOL_CHANGE_DAYS:
        raise HTTPException(429, f"You can change school once every {SCHOOL_CHANGE_DAYS} days")


@router.post("/change/start", dependencies=[rate_limit(20, 3600)])
async def change_school_start(body: StartIn, user: dict = Depends(get_current_user)):
    """Sends a code to an email at the new school. Only recognised school domains can switch."""
    _assert_can_change_school(user)
    email = body.school_email.lower().strip()
    school_domain_status(email)
    if email == (user.get("school_email") or "").lower():
        raise HTTPException(400, "That's already your school email")
    if not await domain_known(email):
        raise HTTPException(400, "We don't recognise that school's email yet. Email support@urezource.ca and we'll add it.")
    await _assert_school_email_free(email, user["id"])
    rec = await db.school_change_codes.find_one({"user_id": user["id"]}) or {}
    t = now()
    if rec.get("last_sent") and (t - as_utc(rec["last_sent"])).total_seconds() < RESEND_SEC:
        raise HTTPException(429, "Please wait a minute before asking for another code")
    sends = [s for s in rec.get("sends", []) if (t - as_utc(s)).total_seconds() < 3600]
    if len(sends) >= MAX_SENDS_HOUR:
        raise HTTPException(429, "Too many codes requested. Try again in an hour.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    subject, html = verification_code_email(user["display_name"], code)
    try:
        await send_email(to=email, subject=subject, html=html)
    except Exception as e:
        logger.error(f"school change email failed: {e}")
        raise HTTPException(502, "Couldn't send the email. Please try again shortly.")
    await db.school_change_codes.update_one({"user_id": user["id"]}, {"$set": {
        "user_id": user["id"], "school_email": email, "code_hash": _hash(code), "attempts": 0,
        "last_sent": t, "sends": sends + [t], "expires_at": t + timedelta(minutes=CODE_TTL_MIN),
    }}, upsert=True)
    return {"ok": True, "sent_to": email, "resend_in": RESEND_SEC}


@router.post("/change/check", dependencies=[rate_limit(30, 3600)])
async def change_school_check(body: ChangeCheckIn, user: dict = Depends(get_current_user)):
    """Confirms the code, then moves the account and its listings to the chosen school."""
    _assert_can_change_school(user)
    rec = await db.school_change_codes.find_one({"user_id": user["id"]})
    if not rec:
        raise HTTPException(400, "Ask for a code first")
    if rec.get("attempts", 0) >= MAX_TRIES:
        raise HTTPException(429, "Too many wrong tries. Ask for a new code.")
    if as_utc(rec["expires_at"]) < now():
        raise HTTPException(400, "That code has expired. Ask for a new one.")
    code = re.sub(r"\D", "", body.code or "")
    await db.school_change_codes.update_one({"user_id": user["id"]}, {"$inc": {"attempts": 1}})
    if len(code) != 6 or not hmac.compare_digest(rec.get("code_hash") or "", _hash(code)):
        raise HTTPException(400, "That code isn't right. Check it and try again.")
    school = await db.institutions.find_one({"id": body.institution_id, "active": True})
    if not school:
        raise HTTPException(400, "Choose your new school from the list")
    await _assert_school_email_free(rec["school_email"], user["id"])
    if not await domain_known(rec["school_email"]):
        raise HTTPException(400, "We don't recognise that school's email yet. Email support@urezource.ca and we'll add it.")
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "school_email": rec["school_email"], "school_email_verified": True, "verified_school": True,
        "verified_school_email": rec["school_email"], "verified_at": now(), "school_pending_review": False,
        "institution_id": school["id"], "institution_name": school["name"], "school_changed_at": now()}})
    await db.listings.update_many({"provider_id": user["id"]}, {"$set": {
        "institution_id": school["id"], "institution_name": school["name"], "provider_verified": True}})
    await db.school_change_codes.delete_one({"user_id": user["id"]})
    u = strip_id(dict(await db.users.find_one({"id": user["id"]})))
    u["needs_verification"] = False
    return u
