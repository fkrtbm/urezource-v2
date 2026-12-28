"""Public seller profiles and favorite sellers."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

import campus
from core import db, now, make_id, get_current_user, get_optional_user, public_user
from trust import is_blocked_between

router = APIRouter(tags=["profiles"])


async def _visible_user(user_id: str, viewer: Optional[dict]) -> dict:
    u = await db.users.find_one({"id": user_id, "status": {"$nin": ["deleted", "suspended"]}})
    if not u or (viewer and viewer["id"] != user_id and await is_blocked_between(viewer["id"], user_id)):
        raise HTTPException(404, "User not found")
    return u


@router.get("/users/{user_id}")
async def get_profile(user_id: str, viewer: Optional[dict] = Depends(get_optional_user)):
    u = await _visible_user(user_id, viewer)
    listings = await db.listings.find({"provider_id": user_id, "status": "active"}, {"_id": 0}).sort("created_at", -1).limit(20).to_list(20)
    listings = campus.redact(viewer, listings)
    guides = await db.guides.find({"author_id": user_id, "status": "published", "sales_paused": {"$ne": True}},
                                  {"_id": 0, "body": 0}).sort("created_at", -1).limit(20).to_list(20)
    for g in guides:
        g["paid"] = int(g.get("price_cents") or 0) > 0
    out = public_user(u)
    out.update({
        "rating_avg": float(u.get("rating_avg") or 0), "rating_count": int(u.get("rating_count") or 0),
        "is_pro": u.get("subscription_tier") == "pro" and u.get("subscription_status") in ("active", "trialing"),
        "listings": listings, "guides": guides,
        "favorited": bool(viewer and await db.favorite_providers.find_one({"user_id": viewer["id"], "provider_id": user_id})),
    })
    return out


@router.post("/favorite-sellers/{provider_id}")
async def toggle_favorite_seller(provider_id: str, user: dict = Depends(get_current_user)):
    if provider_id == user["id"]:
        raise HTTPException(400, "You can't favorite yourself")
    existing = await db.favorite_providers.find_one({"user_id": user["id"], "provider_id": provider_id})
    if existing:
        await db.favorite_providers.delete_many({"user_id": user["id"], "provider_id": provider_id})
        await db.users.update_one({"id": provider_id}, {"$inc": {"favorites_count": -1}})
        return {"favorited": False}
    await _visible_user(provider_id, user)
    await db.favorite_providers.insert_one({"id": make_id(), "user_id": user["id"], "provider_id": provider_id, "created_at": now()})
    await db.users.update_one({"id": provider_id}, {"$inc": {"favorites_count": 1}})
    return {"favorited": True}


@router.get("/favorite-sellers")
async def my_favorite_sellers(user: dict = Depends(get_current_user)):
    rows = await db.favorite_providers.find({"user_id": user["id"]}, {"_id": 0, "provider_id": 1}).to_list(200)
    ids = [r["provider_id"] for r in rows]
    users = await db.users.find({"id": {"$in": ids}, "status": {"$nin": ["deleted", "suspended"]}}, {"_id": 0}).to_list(200)
    return [public_user(u) for u in users]
