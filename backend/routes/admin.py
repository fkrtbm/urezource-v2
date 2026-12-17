"""Admin: school verification review queue."""
from __future__ import annotations

import os
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import db, logger, now, make_id, pw, require_admin
from services import create_notification

router = APIRouter(tags=["admin"])


class SchoolDecisionIn(BaseModel):
    action: Literal["approve", "reject"]
    institution_id: Optional[str] = None


async def ensure_admin() -> None:
    """Creates (or promotes) the admin account named by ADMIN_EMAIL / ADMIN_PASSWORD on startup."""
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not email:
        return
    existing = await db.users.find_one({"email": email})
    if existing:
        if existing.get("role") != "admin":
            await db.users.update_one({"id": existing["id"]}, {"$set": {"role": "admin"}})
        return
    if len(password) < 12:
        logger.warning("ADMIN_EMAIL is set but ADMIN_PASSWORD is missing or shorter than 12 characters; no admin created")
        return
    await db.users.insert_one({
        "id": make_id(), "email": email, "hashed_password": pw.hash(password), "display_name": "uRezource Admin",
        "role": "admin", "role_mode": "customer", "bio": "", "avatar_url": None, "created_at": now(),
        "verified_school": False, "school_email": email, "contact_verified": True,
        "notify_bookings": True, "notify_messages": True, "notify_marketing": False, "notify_guides": True,
        "notify_receipts": True, "auth_providers": ["password"], "token_version": 0})


@router.get("/admin/school-reviews")
async def school_reviews(admin: dict = Depends(require_admin)):
    rows = await db.users.find({"school_pending_review": True, "status": {"$ne": "deleted"}},
                               {"_id": 0, "id": 1, "display_name": 1, "school_email": 1, "created_at": 1}).limit(200).to_list(200)
    return rows


@router.post("/admin/school-reviews/{user_id}")
async def decide_school(user_id: str, body: SchoolDecisionIn, admin: dict = Depends(require_admin)):
    u = await db.users.find_one({"id": user_id, "school_pending_review": True})
    if not u:
        raise HTTPException(404, "Nothing to review for that user")
    if body.action == "approve":
        sets = {"verified_school": True, "verified_school_email": u.get("school_email"), "verified_at": now(),
                "school_pending_review": False}
        if body.institution_id:
            inst = await db.institutions.find_one({"id": body.institution_id})
            if not inst:
                raise HTTPException(404, "Institution not found")
            sets.update(institution_id=inst["id"], institution_name=inst["name"])
        await db.users.update_one({"id": user_id}, {"$set": sets})
        await db.listings.update_many({"provider_id": user_id}, {"$set": {"provider_verified": True, **(
            {"institution_id": sets["institution_id"], "institution_name": sets["institution_name"]} if body.institution_id else {})}})
        title, text = "School verified", "Your school email was approved. You now have the Verified Student badge."
    else:
        await db.users.update_one({"id": user_id}, {"$set": {"school_pending_review": False, "school_rejected_at": now()}})
        title, text = "School not verified", "We couldn't confirm your school email. Contact support@urezource.ca if this is a mistake."
    await create_notification(user_id=user_id, kind="school_review", title=title, body=text)
    return {"ok": True}
