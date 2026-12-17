"""Guides: free or paid (one-time purchase and/or Pro library), co-authoring, search, tags, bookmarks."""
from __future__ import annotations

import asyncio
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator

from core import db, logger, now, make_id, strip_id, get_current_user, get_optional_user, safe_regex
from guide_pricing import PRICE_TIERS_CENTS
from moderation import moderate_listing, suggest_guide_tags
from routes.iap import guide_access
from services import create_notification
from trust import blocked_ids, listing_asks_offapp, guard_text

router = APIRouter(tags=["guides"])

PAID_MIN_BODY_CHARS = 500
PREVIEW_CHARS = 280
ALLOWED_PRICES = (0, *PRICE_TIERS_CENTS)


def _check_price(v):
    if v is not None and v not in ALLOWED_PRICES:
        raise ValueError("Price must be free or one of: " + ", ".join(f"${p / 100:.2f}" for p in PRICE_TIERS_CENTS))
    return v


class GuideIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=20000)
    tags: List[str] = []
    cover_url: Optional[str] = None
    category_slug: Optional[str] = None
    co_author_emails: List[EmailStr] = []
    price_cents: int = 0
    pro_library: bool = False

    _price = field_validator("price_cents")(lambda cls, v: _check_price(v))


class GuideUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    body: Optional[str] = Field(default=None, min_length=1, max_length=20000)
    tags: Optional[List[str]] = None
    cover_url: Optional[str] = None
    price_cents: Optional[int] = None
    pro_library: Optional[bool] = None

    _price = field_validator("price_cents")(lambda cls, v: _check_price(v))


class CoAuthorIn(BaseModel):
    email: EmailStr


def _co(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "display_name": u["display_name"], "avatar_url": u.get("avatar_url")}


def public_guide(g: dict, viewer_id: Optional[str] = None, unlocked: bool = False) -> dict:
    """Co-author emails are private to the primary author. Paid Guides never expose their body without access."""
    if not g:
        return g
    if g.get("author_id") != viewer_id:
        g["co_authors"] = [{k: v for k, v in c.items() if k != "email"} for c in (g.get("co_authors") or [])]
    paid = int(g.get("price_cents") or 0) > 0
    g["paid"] = paid
    if paid and not unlocked:
        g["preview"] = (g.get("body") or "")[:PREVIEW_CHARS]
        g.pop("body", None)
        g["locked"] = True
    else:
        g["locked"] = False
    return g


@router.get("/guides")
async def list_guides(q: str = "", tag: str = "", institution_id: str = "", author_id: str = "", paid: Optional[bool] = None,
                      limit: int = 50, viewer: Optional[dict] = Depends(get_optional_user)):
    query: dict = {"status": "published", "sales_paused": {"$ne": True}}
    if viewer:
        hidden = await blocked_ids(viewer["id"])
        if hidden:
            query["author_id"] = {"$nin": list(hidden)}
    if tag:
        query["tags"] = tag.strip().lower()[:40]
    if institution_id:
        query["institution_id"] = institution_id
    if author_id:
        query["$or"] = [{"author_id": author_id}, {"co_authors.id": author_id}]
    if paid is not None:
        query["price_cents"] = {"$gt": 0} if paid else {"$in": [0, None]}
    if q.strip():
        rx = safe_regex(q)
        # Paid Guide bodies are not searchable, so search can't be used to read them.
        query["$and"] = [{"$or": [{"title": {"$regex": rx, "$options": "i"}}, {"tags": {"$regex": rx, "$options": "i"}},
                                  {"body": {"$regex": rx, "$options": "i"}, "price_cents": {"$in": [0, None]}}]}]
    rows = await db.guides.find(query, {"_id": 0}).sort("created_at", -1).limit(min(limit, 100)).to_list(100)
    return [public_guide(g, viewer["id"] if viewer else None) for g in rows]


@router.get("/guides/tags")
async def guide_tags(limit: int = 20):
    pipeline = [{"$match": {"status": "published"}}, {"$unwind": "$tags"},
                {"$group": {"_id": "$tags", "count": {"$sum": 1}}}, {"$sort": {"count": -1, "_id": 1}}, {"$limit": limit}]
    rows = await db.guides.aggregate(pipeline).to_list(limit)
    return [{"tag": r["_id"], "count": r["count"]} for r in rows]


@router.get("/guides/bookmarks")
async def my_bookmarks(user: dict = Depends(get_current_user)):
    rows = await db.guide_bookmarks.find({"user_id": user["id"]}, {"_id": 0, "guide_id": 1}).to_list(500)
    ids = [r["guide_id"] for r in rows]
    guides = await db.guides.find({"id": {"$in": ids}, "status": "published"}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return {"ids": ids, "guides": [public_guide(g, user["id"]) for g in guides]}


@router.post("/guides/suggest-tags")
async def guide_suggest_tags(body: dict, user: dict = Depends(get_current_user)):
    text = f"{body.get('title', '')}\n{body.get('body', '')}".strip()
    if len(text) < 20:
        return {"tags": [], "ai": False}
    return await suggest_guide_tags(text)


@router.get("/guides/{guide_id}")
async def get_guide(guide_id: str, viewer: Optional[dict] = Depends(get_optional_user)):
    doc = await db.guides.find_one({"id": guide_id, "status": {"$ne": "deleted"}}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Guide not found")
    access = await guide_access(doc, viewer)
    if doc["status"] != "published" and access != "author":
        raise HTTPException(404, "Guide not found")
    await db.guides.update_one({"id": guide_id}, {"$inc": {"views": 1}})
    out = public_guide(doc, viewer["id"] if viewer else None, unlocked=access is not None)
    out["access"] = access
    return out


@router.post("/guides")
async def create_guide(body: GuideIn, user: dict = Depends(get_current_user)):
    await guard_text(user["id"], "guide", body.title, body.body)
    if body.price_cents > 0:
        if not user.get("verified_school"):
            raise HTTPException(403, "Only Verified Students can sell paid Guides")
        if len(body.body) < PAID_MIN_BODY_CHARS:
            raise HTTPException(400, f"Paid Guides need at least {PAID_MIN_BODY_CHARS} characters of content")
    co_authors = []
    for e in body.co_author_emails or []:
        em = str(e).lower().strip()
        if em == user["email"]:
            continue
        co = await db.users.find_one({"email": em, "status": {"$ne": "deleted"}})
        if co and not any(c["id"] == co["id"] for c in co_authors):
            co_authors.append(_co(co))
    data = body.model_dump()
    data.pop("co_author_emails", None)
    data["tags"] = [t.strip().lower().lstrip("#") for t in data["tags"] if t.strip()][:10]
    data["pro_library"] = bool(data["pro_library"] and data["price_cents"] > 0)
    doc = {
        "id": make_id(), "author_id": user["id"], "author_name": user["display_name"],
        "author_avatar_url": user.get("avatar_url"), "co_authors": co_authors,
        "institution_id": user.get("institution_id"), "institution_name": user.get("institution_name"),
        **data, "status": "published", "views": 0, "bookmarks": 0, "purchases": 0, "created_at": now(),
    }
    doc.update(await moderate_listing(f"{body.title}\n{body.body}", doc["id"], "guide", user["id"]))
    if listing_asks_offapp(f"{body.title}\n{body.body}"):
        doc.update({"status": "held", "held_reason": "off_platform_payment", "offapp_flag": True})
    await db.guides.insert_one(doc)
    for co in co_authors:
        await create_notification(
            user_id=co["id"], kind="guide", title=f"{user['display_name']} added you as co-author",
            body=f'"{body.title}": you both get credit on uRezource.',
            link=f"/(app)/guide/{doc['id']}", meta={"guide_id": doc["id"]})
    if doc["status"] == "published" and doc.get("institution_id"):
        asyncio.create_task(_notify_school(doc, {user["id"], *(c["id"] for c in co_authors)}))
    return public_guide(strip_id(doc), user["id"], unlocked=True)


@router.patch("/guides/{guide_id}")
async def update_guide(guide_id: str, body: GuideUpdateIn, user: dict = Depends(get_current_user)):
    guide = await db.guides.find_one({"id": guide_id, "status": {"$ne": "deleted"}})
    if not guide:
        raise HTTPException(404, "Guide not found")
    if guide["author_id"] != user["id"]:
        raise HTTPException(403, "Only the primary author can edit this guide")
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    await guard_text(user["id"], "guide", updates.get("title"), updates.get("body"))
    current_price = int(guide.get("price_cents") or 0)
    if "price_cents" in updates and updates["price_cents"] != current_price:
        if int(guide.get("purchases") or 0) > 0:
            raise HTTPException(409, "The price is locked because this Guide has been purchased")
        if updates["price_cents"] > 0 and not user.get("verified_school"):
            raise HTTPException(403, "Only Verified Students can sell paid Guides")
    new_price = updates.get("price_cents", current_price)
    new_body = updates.get("body", guide.get("body", ""))
    if new_price > 0 and len(new_body) < PAID_MIN_BODY_CHARS:
        raise HTTPException(400, f"Paid Guides need at least {PAID_MIN_BODY_CHARS} characters of content")
    if "tags" in updates:
        updates["tags"] = [t.strip().lower().lstrip("#") for t in updates["tags"] if t.strip()][:10]
    updates["pro_library"] = bool(updates.get("pro_library", guide.get("pro_library")) and new_price > 0)
    if "title" in updates or "body" in updates:
        text = f"{updates.get('title', guide['title'])}\n{new_body}"
        mod = await moderate_listing(text, guide_id, "guide", user["id"])
        if mod.get("status") == "held" or listing_asks_offapp(text):
            mod.update(status="held", held_reason=mod.get("held_reason") or "off_platform_payment")
        updates.update(mod)
    updates["updated_at"] = now()
    await db.guides.update_one({"id": guide_id}, {"$set": updates})
    fresh = await db.guides.find_one({"id": guide_id}, {"_id": 0})
    return public_guide(fresh, user["id"], unlocked=True)


async def _notify_school(guide: dict, skip: set) -> None:
    """Tell classmates at the same school about a new guide (respects notify_guides)."""
    try:
        cursor = db.users.find(
            {"institution_id": guide["institution_id"], "status": {"$ne": "deleted"},
             "notify_guides": {"$ne": False}, "id": {"$nin": list(skip)}},
            {"_id": 0, "id": 1}).limit(500)
        async for u in cursor:
            await create_notification(
                user_id=u["id"], kind="school_guide",
                title=f"New guide at {guide.get('institution_name') or 'your school'}",
                body=f'{guide["author_name"]} posted "{guide["title"][:80]}"',
                link=f"/(app)/guide/{guide['id']}", meta={"guide_id": guide["id"]})
    except Exception as e:
        logger.warning(f"school guide fan-out failed: {e}")


@router.delete("/guides/{guide_id}")
async def delete_guide(guide_id: str, user: dict = Depends(get_current_user)):
    """Guides that have buyers are never deleted for the author: they stop being sold but buyers keep access."""
    guide = await db.guides.find_one({"id": guide_id})
    if not guide:
        raise HTTPException(404)
    is_admin = user.get("role") == "admin"
    if guide["author_id"] != user["id"] and not is_admin:
        raise HTTPException(403, "Only the primary author can delete this guide")
    if int(guide.get("purchases") or 0) > 0 and not is_admin:
        await db.guides.update_one({"id": guide_id}, {"$set": {"sales_paused": True, "sales_paused_at": now()}})
        return {"ok": True, "sales_paused": True}
    await db.guides.update_one({"id": guide_id}, {"$set": {"status": "deleted", "deleted_at": now()}})
    await db.guide_bookmarks.delete_many({"guide_id": guide_id})
    return {"ok": True}


@router.post("/guides/{guide_id}/bookmark")
async def toggle_bookmark(guide_id: str, user: dict = Depends(get_current_user)):
    if not await db.guides.find_one({"id": guide_id, "status": "published"}):
        raise HTTPException(404)
    existing = await db.guide_bookmarks.find_one({"user_id": user["id"], "guide_id": guide_id})
    if existing:
        await db.guide_bookmarks.delete_one({"_id": existing["_id"]})
        await db.guides.update_one({"id": guide_id}, {"$inc": {"bookmarks": -1}})
        return {"bookmarked": False}
    await db.guide_bookmarks.insert_one({"id": make_id(), "user_id": user["id"], "guide_id": guide_id, "created_at": now()})
    await db.guides.update_one({"id": guide_id}, {"$inc": {"bookmarks": 1}})
    return {"bookmarked": True}


@router.post("/guides/{guide_id}/co-authors")
async def add_co_author(guide_id: str, body: CoAuthorIn, user: dict = Depends(get_current_user)):
    guide = await db.guides.find_one({"id": guide_id})
    if not guide:
        raise HTTPException(404)
    if guide["author_id"] != user["id"]:
        raise HTTPException(403, "Only the primary author can add co-authors")
    if int(guide.get("purchases") or 0) > 0:
        raise HTTPException(409, "Co-authors can't be added after a Guide has sold, because earnings are already split")
    em = str(body.email).lower().strip()
    if em == user["email"]:
        raise HTTPException(400, "You are already the author")
    co = await db.users.find_one({"email": em, "status": {"$ne": "deleted"}})
    if not co:
        raise HTTPException(404, "No uRezource user with that email")
    existing = guide.get("co_authors", []) or []
    if any(c["id"] == co["id"] for c in existing):
        raise HTTPException(409, "Already a co-author")
    existing.append(_co(co))
    await db.guides.update_one({"id": guide_id}, {"$set": {"co_authors": existing}})
    await create_notification(
        user_id=co["id"], kind="guide", title=f"{user['display_name']} added you as co-author",
        body=f'"{guide["title"]}": you both get credit.', link=f"/(app)/guide/{guide_id}", meta={"guide_id": guide_id})
    return {"ok": True, "co_authors": existing}


@router.delete("/guides/{guide_id}/co-authors/{co_id}")
async def remove_co_author(guide_id: str, co_id: str, user: dict = Depends(get_current_user)):
    guide = await db.guides.find_one({"id": guide_id})
    if not guide:
        raise HTTPException(404)
    if guide["author_id"] != user["id"] and co_id != user["id"]:
        raise HTTPException(403)
    if int(guide.get("purchases") or 0) > 0:
        raise HTTPException(409, "Co-authors can't change after a Guide has sold")
    remaining = [c for c in (guide.get("co_authors") or []) if c["id"] != co_id]
    await db.guides.update_one({"id": guide_id}, {"$set": {"co_authors": remaining}})
    return {"ok": True, "co_authors": public_guide({"author_id": guide["author_id"], "co_authors": remaining}, user["id"])["co_authors"]}
