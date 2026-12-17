"""Catalog: schools, provinces, categories (seeded at startup, idempotent)."""
from __future__ import annotations

from fastapi import APIRouter

from core import db, make_id, safe_regex
from institutions_seed import CANADIAN_INSTITUTIONS, CATEGORIES, PROVINCES

router = APIRouter(tags=["catalog"])


async def seed_catalog() -> None:
    """Insert missing schools/categories only; edits made by admins are never overwritten."""
    for name, province, kind in CANADIAN_INSTITUTIONS:
        await db.institutions.update_one(
            {"name": name}, {"$setOnInsert": {"id": make_id(), "province": province, "type": kind, "active": True}}, upsert=True)
    for name, slug, listing_type, icon in CATEGORIES:
        await db.categories.update_one(
            {"slug": slug}, {"$setOnInsert": {"id": make_id(), "name": name, "listing_type": listing_type, "icon": icon,
                                               "enabled": True}}, upsert=True)


@router.get("/institutions")
async def list_institutions(q: str = "", province: str = "", limit: int = 100):
    query: dict = {"active": True}
    if province:
        query["province"] = province
    if q.strip():
        query["name"] = {"$regex": safe_regex(q), "$options": "i"}
    return await db.institutions.find(query, {"_id": 0}).sort("name", 1).limit(min(limit, 200)).to_list(200)


@router.get("/provinces")
async def list_provinces():
    return [{"code": c, "name": n} for c, n in PROVINCES]


@router.get("/categories")
async def list_categories():
    return await db.categories.find({"enabled": True}, {"_id": 0}).to_list(200)
