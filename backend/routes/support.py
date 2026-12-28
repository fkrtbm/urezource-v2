"""Support tickets: students write to uRezource support inside the app; staff reply from Admin.

A ticket is one document with its messages inside. Status: open (waiting for staff), answered (staff replied),
resolved. New tickets and student replies email support@urezource.ca; staff replies notify the student in the app.
"""
from __future__ import annotations

from html import escape
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import db, logger, now, make_id, get_current_user, require_admin, rl_check, rl_hit
from services import send_email, email_shell, create_notification

router = APIRouter(tags=["support"])

SUPPORT_EMAIL = "support@urezource.ca"
MAX_UNRESOLVED = 5
MAX_MESSAGES = 100

Category = Literal["booking", "payment", "account", "bug", "other"]


class NewTicketIn(BaseModel):
    category: Category
    subject: str = Field(min_length=3, max_length=100)
    message: str = Field(min_length=1, max_length=2000)
    booking_id: Optional[str] = Field(default=None, max_length=64)


class ReplyIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class StaffReplyIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    resolve: bool = False


def _message(sender: str, text: str) -> dict:
    return {"id": make_id(), "from": sender, "text": text.strip(), "created_at": now()}


def _summary(t: dict) -> dict:
    return {"id": t["id"], "subject": t["subject"], "category": t["category"], "status": t["status"],
            "created_at": t["created_at"], "updated_at": t["updated_at"],
            "preview": t["messages"][-1]["text"][:120], "unread": bool(t.get("user_unread"))}


async def _alert_staff(subject: str, user: dict, ticket: dict, text: str) -> None:
    booking = f" &middot; Booking: {escape(ticket['booking_id'])}" if ticket.get("booking_id") else ""
    inner = (
        f'<p style="font-size:15px"><b>{escape(user.get("display_name", ""))}</b> ({escape(user.get("email", ""))})</p>'
        f'<p style="font-size:13px;color:#555">Category: {escape(ticket["category"])}{booking}</p>'
        f'<p style="font-size:15px;white-space:pre-wrap">{escape(text)}</p>'
        '<p style="font-size:13px;color:#555">Reply in the app: Profile, Admin tools, Support requests.</p>'
    )
    try:
        await send_email(to=SUPPORT_EMAIL, subject=subject, html=email_shell(inner))
    except Exception as e:
        logger.warning(f"support alert email failed: {e}")


async def _own_ticket(ticket_id: str, user_id: str) -> dict:
    t = await db.support_tickets.find_one({"id": ticket_id, "user_id": user_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Request not found")
    return t


@router.post("/support/tickets")
async def create_ticket(body: NewTicketIn, user: dict = Depends(get_current_user)):
    bucket = f"support:{user['id']}"
    rl_check(bucket, 5, 3600)
    rl_hit(bucket)
    if await db.support_tickets.count_documents({"user_id": user["id"], "status": {"$ne": "resolved"}}) >= MAX_UNRESOLVED:
        raise HTTPException(400, f"You already have {MAX_UNRESOLVED} open requests. Wait for a reply or mark one resolved.")
    if body.booking_id:
        b = await db.bookings.find_one({"id": body.booking_id})
        if not b or user["id"] not in (b["customer_id"], b["provider_id"]):
            raise HTTPException(404, "Booking not found")
    t = now()
    doc = {"id": make_id(), "user_id": user["id"], "category": body.category, "subject": body.subject.strip(),
           "booking_id": body.booking_id, "status": "open", "user_unread": False, "created_at": t, "updated_at": t,
           "messages": [_message("user", body.message)]}
    await db.support_tickets.insert_one(dict(doc))
    await _alert_staff(f"New support request: {doc['subject']}", user, doc, body.message)
    return _summary(doc)


@router.get("/support/tickets")
async def my_tickets(user: dict = Depends(get_current_user)):
    rows = await db.support_tickets.find({"user_id": user["id"]}, {"_id": 0}).sort("updated_at", -1).to_list(100)
    return [_summary(r) for r in rows]


@router.get("/support/tickets/{ticket_id}")
async def get_ticket(ticket_id: str, user: dict = Depends(get_current_user)):
    t = await _own_ticket(ticket_id, user["id"])
    if t.get("user_unread"):
        await db.support_tickets.update_one({"id": ticket_id}, {"$set": {"user_unread": False}})
        t["user_unread"] = False
    return t


@router.post("/support/tickets/{ticket_id}/reply")
async def reply_ticket(ticket_id: str, body: ReplyIn, user: dict = Depends(get_current_user)):
    bucket = f"support-reply:{user['id']}"
    rl_check(bucket, 20, 3600)
    rl_hit(bucket)
    t = await _own_ticket(ticket_id, user["id"])
    if len(t["messages"]) >= MAX_MESSAGES:
        raise HTTPException(400, "This request is full. Please start a new one.")
    await db.support_tickets.update_one({"id": ticket_id}, {
        "$push": {"messages": _message("user", body.message)},
        "$set": {"status": "open", "updated_at": now(), "user_unread": False}})
    t = await _own_ticket(ticket_id, user["id"])
    await _alert_staff(f"Reply on support request: {t['subject']}", user, t, body.message)
    return t


@router.post("/support/tickets/{ticket_id}/close")
async def close_ticket(ticket_id: str, user: dict = Depends(get_current_user)):
    await _own_ticket(ticket_id, user["id"])
    await db.support_tickets.update_one({"id": ticket_id}, {"$set": {"status": "resolved", "updated_at": now()}})
    return await _own_ticket(ticket_id, user["id"])


@router.get("/admin/support")
async def admin_list(view: Literal["active", "resolved"] = "active", admin: dict = Depends(require_admin)):
    query = {"status": "resolved"} if view == "resolved" else {"status": {"$in": ["open", "answered"]}}
    rows = await db.support_tickets.find(query, {"_id": 0}).sort("updated_at", 1 if view == "active" else -1).to_list(200)
    ids = list({r["user_id"] for r in rows})
    users = await db.users.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "display_name": 1}).to_list(len(ids) or 1)
    names = {u["id"]: u["display_name"] for u in users}
    return [{**_summary(r), "user_name": names.get(r["user_id"], "Former user")} for r in rows]


@router.get("/admin/support/{ticket_id}")
async def admin_get(ticket_id: str, admin: dict = Depends(require_admin)):
    t = await db.support_tickets.find_one({"id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Request not found")
    u = await db.users.find_one({"id": t["user_id"]}, {"_id": 0, "id": 1, "display_name": 1, "email": 1, "institution_name": 1})
    return {**t, "user": u or {"display_name": "Former user"}}


@router.post("/admin/support/{ticket_id}/reply")
async def admin_reply(ticket_id: str, body: StaffReplyIn, admin: dict = Depends(require_admin)):
    t = await db.support_tickets.find_one({"id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Request not found")
    if len(t["messages"]) >= MAX_MESSAGES:
        raise HTTPException(400, "This request is full")
    await db.support_tickets.update_one({"id": ticket_id}, {
        "$push": {"messages": _message("staff", body.message)},
        "$set": {"status": "resolved" if body.resolve else "answered", "updated_at": now(), "user_unread": True}})
    await create_notification(user_id=t["user_id"], kind="support", title="uRezource Support replied",
                              body=body.message.strip()[:140], link=f"/support/{ticket_id}")
    return await admin_get(ticket_id, admin)
