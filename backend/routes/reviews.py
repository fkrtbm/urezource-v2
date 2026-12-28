"""Two-sided blind reviews. After a booking is completed, the customer and the seller can each review the other once.

A review stays hidden (status "waiting") until both have written one, or 14 days after completion, whichever is first.
The customer's review of the seller carries provider_id + listing_id and counts toward the seller's and listing's rating.
The seller's review of the customer carries customer_id instead, so it can never be mixed into a seller rating.
Reviews written before this change have no status and count as published.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import db, logger, now, make_id, as_utc, strip_id, get_current_user
from services import create_notification
from trust import guard_text

router = APIRouter(tags=["reviews"])

WINDOW = timedelta(days=14)
LIVE = {"$in": ["published", None]}   # None also matches reviews that predate blind reviews


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=1000)


def deadline(b: dict) -> Optional[datetime]:
    """14 days from the payout (a booking only becomes completed then); free bookings use the done time."""
    start = b.get("released_at") or b.get("completed_at")
    return as_utc(start) + WINDOW if start else None


async def _stats(query: dict) -> tuple[float, int]:
    rows = await db.reviews.find({**query, "status": LIVE}, {"_id": 0, "rating": 1}).to_list(5000)
    n = len(rows)
    return (round(sum(r["rating"] for r in rows) / n, 2) if n else 0.0), n


async def recompute(provider_ids: set, listing_ids: set) -> None:
    for pid in provider_ids:
        avg, n = await _stats({"provider_id": pid})
        await db.users.update_one({"id": pid}, {"$set": {"rating_avg": avg, "rating_count": n}})
    for lid in listing_ids:
        avg, n = await _stats({"listing_id": lid})
        await db.listings.update_one({"id": lid}, {"$set": {"rating_avg": avg, "rating_count": n}})


async def reveal(booking_id: str, force: bool = False) -> None:
    """Publishes the waiting reviews of a booking once both are in (or when force is set because time ran out)."""
    revs = await db.reviews.find({"booking_id": booking_id}).to_list(10)
    if not force and len({r["reviewer_id"] for r in revs}) < 2:
        return
    done = await db.reviews.update_many({"booking_id": booking_id, "status": "waiting"},
                                        {"$set": {"status": "published", "published_at": now()}})
    if done.modified_count:
        await recompute({r["provider_id"] for r in revs if r.get("provider_id")},
                        {r["listing_id"] for r in revs if r.get("listing_id")})


async def reveal_due() -> None:
    async for r in db.reviews.find({"status": "waiting"}, {"_id": 0, "booking_id": 1, "created_at": 1}):
        b = await db.bookings.find_one({"id": r["booking_id"]}, {"_id": 0, "completed_at": 1, "released_at": 1}) or {}
        if (deadline(b) or as_utc(r["created_at"]) + WINDOW) <= now():
            await reveal(r["booking_id"], force=True)


async def remind_due() -> None:
    """Once per booking, asks each person who hasn't reviewed yet to review the other. Skips late-cancelled bookings."""
    since = now() - WINDOW
    q = {"status": "completed", "review_prompted": {"$ne": True}, "cancelled_late": {"$ne": True},
         "$or": [{"released_at": {"$gte": since}}, {"released_at": {"$exists": False}, "completed_at": {"$gte": since}}]}
    async for b in db.bookings.find(q, {"_id": 0}).limit(100):
        claim = await db.bookings.update_one({"id": b["id"], "review_prompted": {"$ne": True}}, {"$set": {"review_prompted": True}})
        if not claim.modified_count:
            continue
        for uid, other in ((b["customer_id"], b["provider_name"]), (b["provider_id"], b["customer_name"])):
            if await db.reviews.find_one({"booking_id": b["id"], "reviewer_id": uid}):
                continue
            await create_notification(
                user_id=uid, kind="booking", title="How did it go?",
                body=f"Review {other}. Reviews stay hidden until you've both written one, or after 14 days.",
                link=f"/(app)/booking/{b['id']}", meta={"booking_id": b["id"]})


async def reveal_loop(every_seconds: int = 600) -> None:
    while True:
        try:
            await remind_due()
            await reveal_due()
        except Exception as e:
            logger.error(f"review maintenance failed: {e}")
        await asyncio.sleep(every_seconds)


async def write_review(b: dict, user: dict, rating: int, comment: Optional[str]) -> dict:
    uid = user["id"]
    if uid not in (b["customer_id"], b["provider_id"]):
        raise HTTPException(404, "Booking not found")
    if b["status"] != "completed":
        raise HTTPException(409, "You can leave a review once the booking is complete")
    end = deadline(b)
    if end and end < now():
        raise HTTPException(409, "Reviews close 14 days after a booking is completed")
    if await db.reviews.find_one({"booking_id": b["id"], "reviewer_id": uid}):
        raise HTTPException(409, "You already reviewed this booking")
    await guard_text(uid, "review", comment)
    by_customer = uid == b["customer_id"]
    subject = {"listing_id": b["listing_id"], "provider_id": b["provider_id"]} if by_customer else {"customer_id": b["customer_id"]}
    doc = {"id": make_id(), "booking_id": b["id"], **subject, "listing_title": b.get("listing_title"),
           "reviewer_id": uid, "reviewer_name": user["display_name"], "rating": rating, "comment": comment,
           "created_at": now(), "status": "waiting"}
    try:
        await db.reviews.insert_one(dict(doc))
    except Exception:   # the unique (booking, reviewer) index caught a double tap
        raise HTTPException(409, "You already reviewed this booking")
    flag = "reviewed" if by_customer else "provider_reviewed"
    await db.bookings.update_one({"id": b["id"]}, {"$set": {flag: True, f"{flag}_at": now()}})
    other = b["provider_id"] if by_customer else b["customer_id"]
    both = bool(await db.reviews.find_one({"booking_id": b["id"], "reviewer_id": other}))
    await reveal(b["id"])
    await create_notification(
        user_id=other, kind="booking", title=f"{user['display_name']} left you a review",
        body="Both reviews are in. See what they said." if both else "Write yours to see it. Reviews show once you've both written one, or after 14 days.",
        link=f"/(app)/booking/{b['id']}", meta={"booking_id": b["id"]})
    return strip_id(await db.reviews.find_one({"id": doc["id"]}))


async def booking_part(b: dict, user_id: str) -> dict:
    revs = await db.reviews.find({"booking_id": b["id"]}, {"_id": 0}).to_list(10)
    mine = next((r for r in revs if r["reviewer_id"] == user_id), None)
    theirs = next((r for r in revs if r["reviewer_id"] != user_id), None)
    end = deadline(b)
    shown = theirs if theirs and theirs.get("status", "published") == "published" else None
    return {
        "my_review": mine and {"rating": mine["rating"], "comment": mine.get("comment"), "status": mine.get("status", "published")},
        "they_reviewed": bool(theirs),
        "their_review": shown and {"rating": shown["rating"], "comment": shown.get("comment"), "reviewer_name": shown["reviewer_name"]},
        "can_review": b["status"] == "completed" and not mine and (not end or end > now()),
        "closes_at": end.isoformat() if end else None,
    }


@router.post("/bookings/{booking_id}/review")
async def create_review(booking_id: str, body: ReviewIn, user: dict = Depends(get_current_user)):
    b = await db.bookings.find_one({"id": booking_id})
    if not b or user["id"] not in (b["customer_id"], b["provider_id"]):
        raise HTTPException(404, "Booking not found")
    return await write_review(b, user, body.rating, (body.comment or "").strip() or None)


@router.get("/bookings/{booking_id}/review")
async def get_booking_review(booking_id: str, user: dict = Depends(get_current_user)):
    b = await db.bookings.find_one({"id": booking_id})
    if not b or user["id"] not in (b["customer_id"], b["provider_id"]):
        raise HTTPException(404, "Booking not found")
    end = deadline(b)
    if end and end <= now():
        await reveal(booking_id, force=True)
    return await booking_part(b, user["id"])


@router.get("/users/{user_id}/reviews")
async def user_reviews(user_id: str):
    """Published reviews about this person: as a seller (provider_id) and as a customer (customer_id)."""
    rows = await db.reviews.find({"$or": [{"provider_id": user_id}, {"customer_id": user_id}], "status": LIVE},
                                 {"_id": 0}).sort("created_at", -1).limit(50).to_list(50)
    for r in rows:
        r["kind"] = "seller" if r.get("provider_id") == user_id else "customer"
    return rows
