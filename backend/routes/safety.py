"""Safety: report content or people, block users, and an admin queue to act on reports."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import db, now, make_id, get_current_user, require_admin, rl_check, rl_hit
from trust import maybe_auto_flag, guard_text

router = APIRouter(tags=["safety"])


class ReportIn(BaseModel):
    target_type: Literal["listing", "guide", "user", "booking"]
    target_id: str
    reason: Literal["spam", "scam", "offensive", "unsafe", "off_platform_payment", "other"]
    note: Optional[str] = Field(default=None, max_length=1000)


class BlockIn(BaseModel):
    user_id: str


class ResolveIn(BaseModel):
    action: Literal["dismiss", "remove_content", "suspend_user"]
    note: Optional[str] = Field(default=None, max_length=1000)


async def _subject_user(target_type: str, target_id: str, reporter_id: str) -> str:
    """The person a report is about. Raises 404 if the target doesn't exist, 400 if it is the reporter."""
    if target_type == "listing":
        doc = await db.listings.find_one({"id": target_id, "status": {"$ne": "deleted"}})
        uid = doc and doc["provider_id"]
    elif target_type == "guide":
        doc = await db.guides.find_one({"id": target_id, "status": {"$ne": "deleted"}})
        uid = doc and doc["author_id"]
    elif target_type == "user":
        doc = await db.users.find_one({"id": target_id, "status": {"$ne": "deleted"}})
        uid = doc and doc["id"]
    else:
        doc = await db.bookings.find_one({"id": target_id})
        if doc and reporter_id not in (doc["customer_id"], doc["provider_id"]):
            doc = None
        uid = doc and (doc["provider_id"] if doc["customer_id"] == reporter_id else doc["customer_id"])
    if not doc:
        raise HTTPException(404, "That item no longer exists")
    if uid == reporter_id:
        raise HTTPException(400, "You can't report yourself")
    return uid


@router.post("/reports")
async def create_report(body: ReportIn, user: dict = Depends(get_current_user)):
    bucket = f"report:{user['id']}"
    rl_check(bucket, 10, 3600)   # 10 reports an hour
    rl_hit(bucket)
    await guard_text(user["id"], "report", body.note)
    subject = await _subject_user(body.target_type, body.target_id, user["id"])
    if await db.reports.find_one({"reporter_id": user["id"], "target_type": body.target_type,
                                  "target_id": body.target_id, "status": "open"}):
        return {"ok": True, "duplicate": True}
    await db.reports.insert_one({
        "id": make_id(), "reporter_id": user["id"], "subject_user_id": subject, "target_type": body.target_type,
        "target_id": body.target_id, "reason": body.reason, "note": body.note, "status": "open", "created_at": now()})
    await maybe_auto_flag(subject)
    return {"ok": True}


@router.post("/blocks")
async def block_user(body: BlockIn, user: dict = Depends(get_current_user)):
    if body.user_id == user["id"]:
        raise HTTPException(400, "You can't block yourself")
    if not await db.users.find_one({"id": body.user_id, "status": {"$ne": "deleted"}}):
        raise HTTPException(404, "User not found")
    if not await db.blocks.find_one({"blocker_id": user["id"], "blocked_id": body.user_id}):
        await db.blocks.insert_one({"id": make_id(), "blocker_id": user["id"], "blocked_id": body.user_id, "created_at": now()})
    return {"ok": True}


@router.delete("/blocks/{blocked_id}")
async def unblock_user(blocked_id: str, user: dict = Depends(get_current_user)):
    await db.blocks.delete_many({"blocker_id": user["id"], "blocked_id": blocked_id})
    return {"ok": True}


@router.get("/blocks")
async def my_blocks(user: dict = Depends(get_current_user)):
    rows = await db.blocks.find({"blocker_id": user["id"]}, {"_id": 0}).to_list(500)
    ids = [r["blocked_id"] for r in rows]
    users = await db.users.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "display_name": 1}).to_list(500)
    return [{"id": u["id"], "display_name": u["display_name"]} for u in users]


@router.get("/admin/reports")
async def open_reports(admin: dict = Depends(require_admin)):
    return await db.reports.find({"status": "open"}, {"_id": 0}).sort("created_at", 1).to_list(200)


@router.post("/admin/reports/{report_id}/resolve")
async def resolve_report(report_id: str, body: ResolveIn, admin: dict = Depends(require_admin)):
    r = await db.reports.find_one({"id": report_id, "status": "open"})
    if not r:
        raise HTTPException(404, "Report not found")
    if body.action == "remove_content":
        coll = {"listing": db.listings, "guide": db.guides}.get(r["target_type"])
        if coll is None:
            raise HTTPException(400, "Only listings and guides can be removed")
        await coll.update_one({"id": r["target_id"]}, {"$set": {"status": "deleted", "deleted_at": now(), "removed_by_admin": True}})
    elif body.action == "suspend_user":
        target = await db.users.find_one({"id": r["subject_user_id"]})
        if not target or target.get("role") == "admin":
            raise HTTPException(400, "That account can't be suspended")
        await db.users.update_one({"id": target["id"]}, {"$set": {"status": "suspended", "suspended_at": now()}})
    await db.reports.update_many(
        {"target_type": r["target_type"], "target_id": r["target_id"], "status": "open"},
        {"$set": {"status": "resolved", "action": body.action, "resolution_note": body.note,
                  "resolved_by": admin["id"], "resolved_at": now()}})
    return {"ok": True}
