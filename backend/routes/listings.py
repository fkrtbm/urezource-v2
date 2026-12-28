"""Listings (services and rentals): browse, search, create, edit, favorites, share links."""
from __future__ import annotations

from html import escape
from typing import Optional, List, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

import campus
from core import (
    db, now, as_utc, make_id, strip_id, get_current_user, get_optional_user, safe_regex, PUBLIC_APP_URL, STRIPE_CONFIGURED,
)
from moderation import moderate_listing
from trust import blocked_ids, is_limited, listing_asks_offapp, guard_text, NEW_MAX_LISTINGS
from photo_urls import check_photos

router = APIRouter(tags=["listings"])

MAX_SETUP_DRAFTS = 3  # listings a seller can prepare before payout setup is finished (hidden until then)


class WeeklyAvailability(BaseModel):
    days: List[int] = Field(default_factory=list, max_length=7)   # 0=Mon ... 6=Sun
    start: str = Field(default="09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(default="17:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    slot_minutes: int = Field(default=60, ge=15, le=480)


class PackageIn(BaseModel):
    tier: Literal["basic", "standard", "premium"]
    name: str = Field(min_length=1, max_length=40)
    price_cents: int = Field(ge=0, le=1_000_000)
    description: str = Field(default="", max_length=300)


class ListingIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=4000)
    category_slug: str
    listing_type: Literal["service", "rental"]
    price_cents: int = Field(ge=0, le=1_000_000)
    currency: str = "cad"
    photos: List[str] = Field(default_factory=list, max_length=10)
    location: Optional[str] = None
    availability: Optional[str] = None
    cancellation_policy: Optional[str] = "flexible"
    weekly_availability: Optional[WeeklyAvailability] = None
    duration_minutes: Optional[int] = Field(default=None, ge=15, le=720)   # services only: how long one booking takes
    packages: List[PackageIn] = Field(default_factory=list, max_length=3)
    questions: List[str] = Field(default_factory=list, max_length=5)


class ListingUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, min_length=1, max_length=4000)
    category_slug: Optional[str] = None
    price_cents: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    photos: Optional[List[str]] = Field(default=None, max_length=10)
    location: Optional[str] = None
    availability: Optional[str] = None
    cancellation_policy: Optional[str] = None
    status: Optional[Literal["active", "paused"]] = None
    weekly_availability: Optional[WeeklyAvailability] = None
    duration_minutes: Optional[int] = Field(default=None, ge=15, le=720)
    packages: Optional[List[PackageIn]] = Field(default=None, max_length=3)
    questions: Optional[List[str]] = Field(default=None, max_length=5)


def is_pro_user(u: Optional[dict]) -> bool:
    return bool(u) and u.get("subscription_tier") == "pro" and u.get("subscription_status") in ("active", "trialing")


def boost_active(listing: dict) -> bool:
    until = as_utc(listing.get("boosted_until"))
    return bool(until and until > now())


def payout_ready(user: dict) -> bool:
    """Set by the Stripe Connect webhook once the seller can receive payouts."""
    return bool(user.get("payouts_enabled"))


def needs_payout_setup(user: dict, price_cents: int) -> bool:
    return STRIPE_CONFIGURED and int(price_cents or 0) > 0 and not payout_ready(user)


def rank_feed(rows: list[dict], followed: set | frozenset = frozenset()) -> list[dict]:
    """Boosted first, then sellers the viewer favourited, then Pro, then verified; newest within each group."""
    for r in rows:
        r["is_boosted"] = boost_active(r)
        r["from_favorite"] = r["provider_id"] in followed
    return sorted(rows, key=lambda r: (r["is_boosted"], r["from_favorite"], bool(r.get("provider_pro")),
                                       bool(r.get("provider_verified"))), reverse=True)  # stable sort keeps newest first


async def sync_listing_visibility(provider_id: str, ready: bool) -> None:
    """Paid listings are only public while the seller can receive payouts (called from the Connect webhook)."""
    if ready:
        await db.listings.update_many({"provider_id": provider_id, "status": "pending_payouts"},
                                      {"$set": {"status": "active", "published_at": now()}})
    else:
        await db.listings.update_many({"provider_id": provider_id, "status": "active", "price_cents": {"$gt": 0}},
                                      {"$set": {"status": "pending_payouts"}})


async def _owned_listing(listing_id: str, user: dict) -> dict:
    listing = await db.listings.find_one({"id": listing_id})
    if not listing or listing.get("status") == "deleted":
        raise HTTPException(404, "Listing not found")
    if listing["provider_id"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(403, "Not your listing")
    return listing


@router.get("/listings")
async def list_listings(q: str = "", category_slug: str = "", listing_type: str = "", institution_id: str = "",
                        limit: int = 50, viewer: Optional[dict] = Depends(get_optional_user)):
    query: dict = {"status": "active"}
    if viewer:
        hidden = await blocked_ids(viewer["id"])
        if hidden:
            query["provider_id"] = {"$nin": list(hidden)}
    if category_slug:
        query["category_slug"] = category_slug
    if listing_type:
        query["listing_type"] = listing_type
    if institution_id:
        query["institution_id"] = institution_id
    if q.strip():
        rx = safe_regex(q)
        query["$or"] = [{"title": {"$regex": rx, "$options": "i"}}, {"description": {"$regex": rx, "$options": "i"}}]
    rows = await db.listings.find(query, {"_id": 0}).sort("created_at", -1).limit(300).to_list(300)
    seen = {r["id"] for r in rows}  # boosted listings always make the cut, however old
    boosted = await db.listings.find({**query, "boosted_until": {"$gt": now()}}, {"_id": 0}).limit(100).to_list(100)
    rows += [r for r in boosted if r["id"] not in seen]
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    followed: set[str] = set()
    if viewer:
        followed = {f["provider_id"] async for f in db.favorite_providers.find({"user_id": viewer["id"]}, {"_id": 0, "provider_id": 1})}
    return campus.redact(viewer, rank_feed(rows, followed)[:min(limit, 100)])


@router.get("/my/listings")
async def my_listings(user: dict = Depends(get_current_user)):
    return await db.listings.find({"provider_id": user["id"], "status": {"$ne": "deleted"}}, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.get("/listings/{listing_id}")
async def get_listing(listing_id: str, viewer: Optional[dict] = Depends(get_optional_user)):
    doc = await db.listings.find_one({"id": listing_id, "status": {"$ne": "deleted"}}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Listing not found")
    is_owner_or_admin = viewer and (viewer["id"] == doc["provider_id"] or viewer.get("role") == "admin")
    if doc.get("status") in ("pending_payouts", "held") and not is_owner_or_admin:
        raise HTTPException(404, "Listing not found")
    if campus.is_locked(viewer, doc):   # another school's listing without Pro: teaser only
        return campus.teaser(doc)
    if viewer and viewer["id"] != doc["provider_id"]:  # daily views, for boost results
        await db.listing_views.update_one({"listing_id": listing_id, "day": now().date().isoformat()}, {"$inc": {"views": 1}}, upsert=True)
    p = await db.users.find_one({"id": doc["provider_id"]}, {"_id": 0, "reply_minutes": 1, "reply_count": 1, "order_status": 1})
    doc["provider_order_status"] = p.get("order_status") if p and p.get("order_status") in ("open", "closed") else None
    doc["provider_reply_minutes"] = p.get("reply_minutes") if p and (p.get("reply_count") or 0) >= 3 else None
    return doc


@router.get("/listings/{listing_id}/similar")
async def similar_listings(listing_id: str, limit: int = 8, viewer: Optional[dict] = Depends(get_optional_user)):
    """Alternatives: same category first, then same type; same school and verified providers rank higher."""
    base = await db.listings.find_one({"id": listing_id})
    if not base:
        raise HTTPException(404, "Listing not found")
    hidden = list(await blocked_ids(viewer["id"])) if viewer else []
    q = {"status": "active", "id": {"$ne": listing_id}, "provider_id": {"$nin": hidden + [base["provider_id"]]},
         "$or": [{"category_slug": base.get("category_slug")}, {"listing_type": base.get("listing_type")}]}
    rows = await db.listings.find(q, {"_id": 0}).limit(200).to_list(200)
    words = {w for w in (base.get("title", "") + " " + " ".join(base.get("tags") or [])).lower().split() if len(w) > 3}

    def score(l: dict) -> float:
        s = 4 if l.get("category_slug") == base.get("category_slug") else 0
        s += 1 if l.get("listing_type") == base.get("listing_type") else 0
        s += 2 if base.get("institution_id") and l.get("institution_id") == base.get("institution_id") else 0
        s += 1 if l.get("provider_verified") else 0
        s += min(len(words & set(l.get("title", "").lower().split())), 3)
        return s + float(l.get("rating_avg") or 0) / 5
    rows.sort(key=score, reverse=True)
    return campus.redact(viewer, rows[:max(1, min(limit, 20))])


@router.post("/listings")
async def create_listing(body: ListingIn, user: dict = Depends(get_current_user)):
    await guard_text(user["id"], "listing", body.title, body.description,
                     " ".join(p.name + " " + p.description for p in body.packages), " ".join(body.questions))
    check_photos(body.photos)
    if not await db.categories.find_one({"slug": body.category_slug, "listing_type": body.listing_type, "enabled": True}):
        raise HTTPException(400, "Pick a category that matches the listing type")
    if is_limited(user):
        active = await db.listings.count_documents({"provider_id": user["id"], "status": {"$in": ["active", "held"]}})
        if active >= NEW_MAX_LISTINGS:
            raise HTTPException(403, f"New or unverified accounts can have up to {NEW_MAX_LISTINGS} active listings. "
                                     "Verify your school email to unlock more.")
    doc = {
        "id": make_id(), "provider_id": user["id"], "provider_name": user["display_name"],
        "provider_verified": bool(user.get("verified_school")),
        "institution_id": user.get("institution_id"), "institution_name": user.get("institution_name"),
        **body.model_dump(),
        "status": "active", "rating_avg": 0.0, "rating_count": 0, "created_at": now(),
        "provider_pro": is_pro_user(user), "is_boosted": False, "boosted_until": None,
    }
    if body.listing_type == "rental":
        doc["duration_minutes"] = None   # rentals are booked by the day
    doc.update(await moderate_listing(f"{body.title}\n{body.description}", doc["id"], "listing", user["id"]))
    if listing_asks_offapp(f"{body.title}\n{body.description}"):
        doc.update({"status": "held", "held_reason": "off_platform_payment", "offapp_flag": True})
    if doc["status"] == "active" and needs_payout_setup(user, body.price_cents):
        drafts = await db.listings.count_documents({"provider_id": user["id"], "status": "pending_payouts"})
        if drafts >= MAX_SETUP_DRAFTS:
            raise HTTPException(403, f"Finish your payout setup to publish. You can prepare up to {MAX_SETUP_DRAFTS} listings before then.")
        doc["status"] = "pending_payouts"  # saved, hidden from everyone until the seller can get paid
    await db.listings.insert_one(doc)
    return strip_id(doc)


@router.patch("/listings/{listing_id}")
async def update_listing(listing_id: str, body: ListingUpdateIn, user: dict = Depends(get_current_user)):
    listing = await _owned_listing(listing_id, user)
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if listing.get("listing_type") == "rental":
        updates.pop("duration_minutes", None)   # only services have a length
    await guard_text(user["id"], "listing", updates.get("title"), updates.get("description"))
    if body.photos is not None:
        check_photos(body.photos)
    if "status" in updates and listing.get("status") in ("held", "pending_payouts"):
        updates.pop("status")  # held listings are released only by admins; setup drafts go live when payouts are ready
    if updates.get("status") == "active" and needs_payout_setup(user, updates.get("price_cents", listing.get("price_cents", 0))):
        updates["status"] = "pending_payouts"
    if "title" in updates or "description" in updates:
        text = f"{updates.get('title', listing['title'])}\n{updates.get('description', listing['description'])}"
        mod = await moderate_listing(text, listing_id, "listing", user["id"])
        if listing_asks_offapp(text):
            mod.update(status="held", held_reason="off_platform_payment", offapp_flag=True)
        updates.update(mod)
    updates["updated_at"] = now()
    await db.listings.update_one({"id": listing_id}, {"$set": updates})
    return await db.listings.find_one({"id": listing_id}, {"_id": 0})


@router.delete("/listings/{listing_id}")
async def delete_listing(listing_id: str, user: dict = Depends(get_current_user)):
    await _owned_listing(listing_id, user)
    await db.listings.update_one({"id": listing_id}, {"$set": {"status": "deleted", "deleted_at": now()}})
    await db.favorites.delete_many({"listing_id": listing_id})
    return {"ok": True}


@router.post("/favorites/{listing_id}")
async def toggle_favorite(listing_id: str, user: dict = Depends(get_current_user)):
    existing = await db.favorites.find_one({"user_id": user["id"], "listing_id": listing_id})
    if existing:
        await db.favorites.delete_one({"_id": existing["_id"]})
        return {"favorited": False}
    if not await db.listings.find_one({"id": listing_id, "status": "active"}):
        raise HTTPException(404, "Listing not found")
    await db.favorites.insert_one({"id": make_id(), "user_id": user["id"], "listing_id": listing_id, "created_at": now()})
    return {"favorited": True}


@router.get("/favorites")
async def get_favorites(user: dict = Depends(get_current_user)):
    favs = await db.favorites.find({"user_id": user["id"]}, {"_id": 0}).to_list(200)
    ids = [f["listing_id"] for f in favs]
    rows = await db.listings.find({"id": {"$in": ids}, "status": "active"}, {"_id": 0}).to_list(200)
    return campus.redact(user, rows)


@router.get("/favorites/ids")
async def favorite_ids(user: dict = Depends(get_current_user)):
    favs = await db.favorites.find({"user_id": user["id"]}, {"_id": 0, "listing_id": 1}).to_list(500)
    return {"ids": [f["listing_id"] for f in favs]}


@router.get("/share/listing/{listing_id}")
async def share_listing_page(listing_id: str):
    l = await db.listings.find_one({"id": listing_id, "status": "active"})
    if not l:
        return Response(content="<h1>Listing not found</h1>", media_type="text/html", status_code=404)
    price = "Free" if l["price_cents"] == 0 else f"${l['price_cents'] / 100:.0f} {str(l.get('currency') or 'cad').upper()}"
    desc, title = escape((l.get("description") or "")[:180]), escape(l["title"])
    provider, inst = escape(l.get("provider_name") or ""), escape(l.get("institution_name") or "")
    by = f"by {provider}" + (f" at {inst}" if inst else "")
    if campus.LOCK_ON and l.get("institution_id"):   # shared pages are public, so they only get the teaser view
        desc, by = "", f"Student at {inst or 'another school'}"
    deep_link = escape(f"{PUBLIC_APP_URL.rstrip('/')}/listing/{listing_id}", quote=True)
    html = f"""<!doctype html><html><head>
<meta charset="utf-8">
<title>{title} - uRezource</title>
<meta property="og:title" content="{title} - uRezource">
<meta property="og:description" content="{price} - {desc} - {by}">
<meta property="og:url" content="{deep_link}">
<meta name="twitter:card" content="summary_large_image">
<meta http-equiv="refresh" content="1;url={deep_link}">
<style>body{{font-family:-apple-system,sans-serif;padding:32px;max-width:600px;margin:auto;background:#000;color:#F5F3EE}}
h1{{color:#7BAF77}} .price{{font-size:24px;font-weight:800;color:#7BAF77}}
a{{display:inline-block;margin-top:24px;padding:14px 24px;background:#7BAF77;color:#0A0A0A;border-radius:999px;text-decoration:none;font-weight:700}}</style>
</head><body>
<h1>uRezource</h1>
<h2>{title}</h2>
<div class="price">{price}</div>
<p>{desc}</p>
<p><em>{by}</em></p>
<a href="{deep_link}">Open in uRezource</a>
</body></html>"""
    return Response(content=html, media_type="text/html")


@router.get("/listings/{listing_id}/share")
async def get_share_link(listing_id: str):
    if not await db.listings.find_one({"id": listing_id, "status": "active"}):
        raise HTTPException(404)
    base = PUBLIC_APP_URL.rstrip("/")
    return {"url": f"{base}/api/share/listing/{listing_id}", "deep_link": f"{base}/listing/{listing_id}"}
