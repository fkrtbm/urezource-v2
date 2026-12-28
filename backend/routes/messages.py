"""Direct messages between two users. One conversation per pair; blocks are enforced on start, list and send.

A user can set an automatic greeting (PUT /me/greeting). The first time someone messages them, and only if they haven't
written in that conversation yet, the greeting is added once as a message from them, marked auto.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import db, now, make_id, get_current_user, rl_check, rl_hit
from services import create_notification
from trust import blocked_ids, is_blocked_between, guard_text, listing_asks_offapp, offapp_signals, OFFAPP_WARNING

router = APIRouter(tags=["messages"])


class StartIn(BaseModel):
    recipient_id: str


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class GreetingIn(BaseModel):
    text: str = Field(default="", max_length=300)


def _pair_key(a: str, b: str) -> str:
    return "|".join(sorted((a, b)))


def _other(conv: dict, uid: str) -> str:
    return next(p for p in conv["participant_ids"] if p != uid)


def _view(conv: dict, uid: str) -> dict:
    other = _other(conv, uid)
    return {"id": conv["id"], "other_id": other, "other_name": conv["names"].get(other, "User"),
            "last_message": conv.get("last_message"), "last_at": conv.get("last_at"),
            "unread": int((conv.get("unread") or {}).get(uid, 0))}


async def _load(conv_id: str, uid: str) -> dict:
    conv = await db.conversations.find_one({"id": conv_id})
    if not conv or uid not in conv["participant_ids"]:
        raise HTTPException(404, "Conversation not found")
    return conv


async def _maybe_greet(conv: dict, sender_id: str, recipient_id: str, after) -> None:
    """Adds the recipient's automatic greeting once per conversation, and never after they have written."""
    if conv.get("greeting_sent"):
        return
    rec = await db.users.find_one({"id": recipient_id}, {"_id": 0, "auto_greeting": 1, "status": 1})
    text = ((rec or {}).get("auto_greeting") or "").strip()
    if not text or rec.get("status") in ("deleted", "suspended"):
        return
    if await db.messages.count_documents({"conversation_id": conv["id"], "sender_id": recipient_id}, limit=1):
        return
    claim = await db.conversations.update_one({"id": conv["id"], "greeting_sent": {"$ne": True}},
                                              {"$set": {"greeting_sent": True}})
    if claim.modified_count == 0:   # another request got there first
        return
    await db.messages.insert_one({"id": make_id(), "conversation_id": conv["id"], "sender_id": recipient_id, "text": text,
                                  "auto": True, "offapp": False, "created_at": after + timedelta(milliseconds=1)})
    await db.conversations.update_one({"id": conv["id"]}, {"$inc": {f"unread.{sender_id}": 1}})


@router.put("/me/greeting")
async def set_greeting(body: GreetingIn, user: dict = Depends(get_current_user)):
    """Saves the automatic greeting. An empty text turns it off."""
    text = body.text.strip()
    if text:
        await guard_text(user["id"], "greeting", text)
        if offapp_signals(text):
            raise HTTPException(400, "Keep phone numbers, emails and outside payment apps out of your greeting")
    await db.users.update_one({"id": user["id"]}, {"$set": {"auto_greeting": text}})
    return {"auto_greeting": text}


@router.post("/conversations")
async def start_conversation(body: StartIn, user: dict = Depends(get_current_user)):
    if body.recipient_id == user["id"]:
        raise HTTPException(400, "You can't message yourself")
    other = await db.users.find_one({"id": body.recipient_id, "status": {"$nin": ["deleted", "suspended"]}})
    if not other:
        raise HTTPException(404, "User not found")
    if await is_blocked_between(user["id"], other["id"]):
        raise HTTPException(403, "You can't message this person")
    key = _pair_key(user["id"], other["id"])
    conv = await db.conversations.find_one({"pair_key": key})
    if not conv:
        conv = {"id": make_id(), "pair_key": key, "participant_ids": [user["id"], other["id"]],
                "names": {user["id"]: user["display_name"], other["id"]: other["display_name"]},
                "unread": {}, "last_message": None, "last_at": now(), "created_at": now()}
        try:
            await db.conversations.insert_one(dict(conv))
        except Exception:   # two people started at once; the unique pair_key index keeps one
            conv = await db.conversations.find_one({"pair_key": key})
    conv.pop("_id", None)
    return _view(conv, user["id"])


@router.get("/conversations")
async def list_conversations(user: dict = Depends(get_current_user)):
    hidden = await blocked_ids(user["id"])
    rows = await db.conversations.find({"participant_ids": user["id"]}, {"_id": 0}).sort("last_at", -1).limit(100).to_list(100)
    return [_view(c, user["id"]) for c in rows if c.get("last_message") and _other(c, user["id"]) not in hidden]


@router.get("/conversations/{conv_id}/messages")
async def get_messages(conv_id: str, user: dict = Depends(get_current_user)):
    conv = await _load(conv_id, user["id"])
    other = _other(conv, user["id"])
    rows = await db.messages.find({"conversation_id": conv_id}, {"_id": 0}).sort("created_at", -1).limit(100).to_list(100)
    await db.conversations.update_one({"id": conv_id}, {"$set": {f"unread.{user['id']}": 0}})
    return {"messages": list(reversed(rows)), "other_id": other, "other_name": conv["names"].get(other, "User"),
            "blocked": await is_blocked_between(user["id"], other)}


@router.post("/conversations/{conv_id}/messages")
async def send_message(conv_id: str, body: MessageIn, user: dict = Depends(get_current_user)):
    conv = await _load(conv_id, user["id"])
    other = _other(conv, user["id"])
    if await is_blocked_between(user["id"], other):
        raise HTTPException(403, "You can't message this person")
    bucket = f"msg:{user['id']}"
    rl_check(bucket, 30, 60)
    rl_hit(bucket)
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "Message can't be empty")
    await guard_text(user["id"], "message", text)
    offapp = listing_asks_offapp(text)
    ts = now()
    msg = {"id": make_id(), "conversation_id": conv_id, "sender_id": user["id"], "text": text, "offapp": offapp, "created_at": ts}
    await db.messages.insert_one(dict(msg))
    await db.conversations.update_one(
        {"id": conv_id},
        {"$set": {"last_message": text[:120], "last_at": ts, "last_sender_id": user["id"]}, "$inc": {f"unread.{other}": 1}})
    if int((conv.get("unread") or {}).get(other, 0)) == 0:   # one alert per unread run, not one per message
        await create_notification(user_id=other, kind="message", title=user["display_name"], body=text[:100],
                                  link=f"/conversation/{conv_id}", meta={"conversation_id": conv_id})
    await _maybe_greet(conv, user["id"], other, ts)
    msg.pop("_id", None)
    if offapp:
        msg["warning"] = OFFAPP_WARNING
    return msg
