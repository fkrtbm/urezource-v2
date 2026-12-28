"""In-app notification inbox and Expo push token registration. Also mounts the add-to-calendar routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from core import db, now, get_current_user
from routes import calendar_feed

router = APIRouter(tags=["notifications"])
router.include_router(calendar_feed.router)   # mounted here so server.py stays untouched; can move there later


class PushIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


@router.get("/notifications")
async def list_notifications(user: dict = Depends(get_current_user)):
    rows = await db.notifications.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).limit(50).to_list(50)
    unread = await db.notifications.count_documents({"user_id": user["id"], "read": False})
    return {"items": rows, "unread": unread}


@router.post("/notifications/read-all")
async def read_all(user: dict = Depends(get_current_user)):
    await db.notifications.update_many({"user_id": user["id"], "read": False}, {"$set": {"read": True}})
    return {"ok": True}


@router.post("/notifications/{notification_id}/read")
async def read_one(notification_id: str, user: dict = Depends(get_current_user)):
    await db.notifications.update_one({"id": notification_id, "user_id": user["id"]}, {"$set": {"read": True}})
    return {"ok": True}


@router.post("/push/register")
async def register_push(body: PushIn, user: dict = Depends(get_current_user)):
    await db.push_tokens.update_one({"token": body.token}, {"$set": {"user_id": user["id"], "token": body.token, "updated_at": now()}}, upsert=True)
    return {"ok": True}


@router.post("/push/unregister")
async def unregister_push(body: PushIn, user: dict = Depends(get_current_user)):
    await db.push_tokens.delete_many({"token": body.token, "user_id": user["id"]})
    return {"ok": True}
