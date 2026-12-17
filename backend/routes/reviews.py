"""Reviews: the customer rates the seller once a booking is completed. One review per booking."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import db, now, make_id, get_current_user
from services import create_notification
from trust import guard_text

router = APIRouter(tags=["reviews"])


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=1000)


async def _stats(query: dict) -> tuple[float, int]:
    rows = await db.reviews.find(query, {"_id": 0, "rating": 1}).to_list(5000)
    n = len(rows)
    return (round(sum(r["rating"] for r in rows) / n, 2) if n else 0.0), n


@router.post("/bookings/{booking_id}/review")
async def create_review(booking_id: str, body: ReviewIn, user: dict = Depends(get_current_user)):
    b = await db.bookings.find_one({"id": booking_id})
    if not b or b["customer_id"] != user["id"]:
        raise HTTPException(404, "Booking not found")
    if b["status"] != "completed":
        raise HTTPException(409, "You can leave a review once the booking is complete")
    if await db.reviews.find_one({"booking_id": booking_id}):
        raise HTTPException(409, "You already reviewed this booking")
    comment = (body.comment or "").strip() or None
    await guard_text(user["id"], "review", comment)
    doc = {"id": make_id(), "booking_id": booking_id, "listing_id": b["listing_id"], "listing_title": b["listing_title"],
           "provider_id": b["provider_id"], "reviewer_id": user["id"], "reviewer_name": user["display_name"],
           "rating": body.rating, "comment": comment, "created_at": now()}
    try:
        await db.reviews.insert_one(dict(doc))
    except Exception:   # the unique booking_id index caught a double tap
        raise HTTPException(409, "You already reviewed this booking")
    avg, n = await _stats({"provider_id": b["provider_id"]})
    await db.users.update_one({"id": b["provider_id"]}, {"$set": {"rating_avg": avg, "rating_count": n}})
    avg, n = await _stats({"listing_id": b["listing_id"]})
    await db.listings.update_one({"id": b["listing_id"]}, {"$set": {"rating_avg": avg, "rating_count": n}})
    await create_notification(user_id=b["provider_id"], kind="booking", title="New review",
                              body=f'{user["display_name"]} left {body.rating} out of 5 stars',
                              link=f"/user/{b['provider_id']}", meta={"booking_id": booking_id})
    doc.pop("_id", None)
    return doc


@router.get("/bookings/{booking_id}/review")
async def get_booking_review(booking_id: str, user: dict = Depends(get_current_user)):
    b = await db.bookings.find_one({"id": booking_id})
    if not b or user["id"] not in (b["customer_id"], b["provider_id"]):
        raise HTTPException(404, "Booking not found")
    return {"review": await db.reviews.find_one({"booking_id": booking_id}, {"_id": 0})}


@router.get("/users/{user_id}/reviews")
async def user_reviews(user_id: str):
    rows = await db.reviews.find({"provider_id": user_id}, {"_id": 0}).sort("created_at", -1).limit(50).to_list(50)
    return rows
