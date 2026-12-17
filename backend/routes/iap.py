"""Paid Guides + Pro: access checks, purchase intents, RevenueCat webhook, monthly author pool."""
from __future__ import annotations

import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.errors import DuplicateKeyError

from core import db, logger, now, make_id, get_current_user, get_optional_user, require_admin
from guide_pricing import (
    PRO_PRODUCT_PREFIX, PRICE_TIERS_CENTS, product_id_for, price_from_product, iap_split, equal_shares,
    pro_pool_cents, distribute_pool,
)

router = APIRouter(tags=["iap"])

PRO_GRANT_EVENTS = {"INITIAL_PURCHASE", "RENEWAL", "UNCANCELLATION", "PRODUCT_CHANGE"}


def _is_pro(u: Optional[dict]) -> bool:
    return bool(u) and u.get("subscription_tier") == "pro" and u.get("subscription_status") in ("active", "trialing")


def _author_ids(guide: dict) -> list[str]:
    return [guide["author_id"], *[c["id"] for c in (guide.get("co_authors") or [])]]


async def guide_access(guide: dict, user: Optional[dict]) -> Optional[str]:
    """'free' | 'author' | 'purchased' | 'pro' | None (no access)."""
    if int(guide.get("price_cents") or 0) == 0:
        return "free"
    if not user:
        return None
    if user["id"] in _author_ids(guide) or user.get("role") == "admin":
        return "author"
    if await db.guide_purchases.find_one({"user_id": user["id"], "guide_id": guide["id"], "status": "granted"}):
        return "purchased"
    if guide.get("pro_library") and _is_pro(user):
        return "pro"
    return None


@router.get("/guides/{guide_id}/content")
async def guide_content(guide_id: str, viewer: Optional[dict] = Depends(get_optional_user)):
    guide = await db.guides.find_one({"id": guide_id, "status": "published"}, {"_id": 0})
    if not guide:
        raise HTTPException(404, "Guide not found")
    access = await guide_access(guide, viewer)
    if access is None:
        price = int(guide.get("price_cents") or 0)
        raise HTTPException(402, {"price_cents": price, "product_id": product_id_for(price),
                                  "pro_available": bool(guide.get("pro_library"))})
    if access == "pro":
        month = now().strftime("%Y-%m")
        await db.pro_reads.update_one(
            {"guide_id": guide_id, "reader_id": viewer["id"], "month": month},
            {"$setOnInsert": {"id": make_id(), "author_ids": _author_ids(guide), "created_at": now()}}, upsert=True)
    return {"id": guide["id"], "title": guide["title"], "body": guide["body"], "access": access}


@router.post("/guides/{guide_id}/purchase-intent")
async def purchase_intent(guide_id: str, user: dict = Depends(get_current_user)):
    """Call before opening the store sheet; the webhook matches the store purchase to this intent."""
    guide = await db.guides.find_one({"id": guide_id, "status": "published", "sales_paused": {"$ne": True}}, {"_id": 0})
    if not guide:
        raise HTTPException(404, "Guide not found")
    price = int(guide.get("price_cents") or 0)
    if price not in PRICE_TIERS_CENTS:
        raise HTTPException(400, "This Guide is free or has an unsupported price")
    if await guide_access(guide, user) in ("author", "purchased"):
        raise HTTPException(409, "You already have access to this Guide")
    pid = product_id_for(price)
    pending = await db.guide_purchases.find_one({"user_id": user["id"], "guide_id": guide_id, "status": "pending",
                                                 "expires_at": {"$gt": now()}}, {"_id": 0})
    if pending:
        return {"purchase_id": pending["id"], "product_id": pid}
    doc = {"id": make_id(), "user_id": user["id"], "guide_id": guide_id, "product_id": pid, "price_cents": price,
           "status": "pending", "created_at": now(), "expires_at": now() + timedelta(hours=1)}
    await db.guide_purchases.insert_one(doc)
    return {"purchase_id": doc["id"], "product_id": pid}


def _dt(ms) -> Optional[datetime]:
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc) if ms else None


def _cents(ev: dict) -> int:
    val = ev.get("price_in_purchased_currency")
    return int(round(float(val) * 100)) if val else 0


@router.post("/webhooks/revenuecat")
async def revenuecat_webhook(request: Request):
    secret = os.environ.get("REVENUECAT_WEBHOOK_AUTH", "")
    if not secret:
        raise HTTPException(503, "Webhook not configured")
    got = (request.headers.get("authorization") or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(got, secret.removeprefix("Bearer ").strip()):
        raise HTTPException(401, "Unauthorized")
    ev = (await request.json()).get("event") or {}
    eid = ev.get("id")
    if not eid:
        raise HTTPException(400, "Missing event id")
    try:
        await db.iap_events.insert_one({"_id": eid, "type": ev.get("type"), "created_at": now()})
    except DuplicateKeyError:
        return {"ok": True, "duplicate": True}

    user = await db.users.find_one({"id": ev.get("app_user_id")})
    if not user:
        return {"ok": True, "ignored": "unknown_user"}
    etype, pid = ev.get("type"), ev.get("product_id") or ""
    uid = user["id"]
    at = _dt(ev.get("purchased_at_ms")) or now()
    currency = (ev.get("currency") or "CAD").upper()

    if pid.startswith(PRO_PRODUCT_PREFIX):
        if etype in PRO_GRANT_EVENTS:
            trial = ev.get("period_type") == "TRIAL"
            await db.users.update_one({"id": uid}, {"$set": {
                "subscription_tier": "pro", "subscription_status": "trialing" if trial else "active",
                "subscription_source": "iap", "subscription_expires_at": _dt(ev.get("expiration_at_ms")),
                "cancel_at_period_end": False}})
            gross = _cents(ev)
            if etype in ("INITIAL_PURCHASE", "RENEWAL") and not trial and gross > 0:
                await db.iap_ledger.insert_one({"id": make_id(), "event_id": eid, "kind": "pro", "user_id": uid,
                                                "product_id": pid, "gross_cents": gross, "currency": currency,
                                                "store": ev.get("store"), "environment": ev.get("environment"), "at": at})
        elif etype == "CANCELLATION":
            await db.users.update_one({"id": uid}, {"$set": {"cancel_at_period_end": True}})
        elif etype == "EXPIRATION":
            await db.users.update_one({"id": uid}, {"$set": {"subscription_status": "expired"}})
        elif etype == "BILLING_ISSUE":
            await db.users.update_one({"id": uid}, {"$set": {"subscription_status": "past_due"}})
        return {"ok": True}

    tier = price_from_product(pid)
    if tier and etype == "NON_RENEWING_PURCHASE":
        intent = await db.guide_purchases.find_one(
            {"user_id": uid, "product_id": pid, "status": "pending", "expires_at": {"$gt": now()}}, sort=[("created_at", 1)])
        if not intent:
            await db.iap_unmatched.insert_one({"id": make_id(), "event_id": eid, "user_id": uid, "product_id": pid,
                                               "created_at": now()})
            logger.warning(f"guide purchase without intent: user={uid} product={pid}")
            return {"ok": True, "unmatched": True}
        guide = await db.guides.find_one({"id": intent["guide_id"]})
        author = await db.users.find_one({"id": guide["author_id"]}) if guide else None
        split = iap_split(_cents(ev) or tier, author_is_pro=_is_pro(author))
        await db.guide_purchases.update_one({"id": intent["id"]}, {"$set": {
            "status": "granted", "granted_at": now(), "event_id": eid, "currency": currency, "split": split,
            "store": ev.get("store"), "environment": ev.get("environment")}})
        if guide:
            for author_id, cents in equal_shares(split["author_cents"], _author_ids(guide)).items():
                await db.author_earnings.insert_one({
                    "id": make_id(), "kind": "guide_sale", "purchase_id": intent["id"], "guide_id": guide["id"],
                    "author_id": author_id, "cents": cents, "currency": currency, "status": "pending_payout",
                    "created_at": now()})
            await db.guides.update_one({"id": guide["id"]}, {"$inc": {"purchases": 1}})
    return {"ok": True}


@router.post("/admin/pro-pool/{month}")
async def close_pro_pool(month: str, admin: dict = Depends(require_admin)):
    """Close a month (YYYY-MM): pool = share of Pro proceeds, split by unique Pro readers per Guide.

    Each ledger entry carries its own `fee_bps` when it was not paid through an app store (website payments)."""
    try:
        start = datetime.strptime(month, "%Y-%m").replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(400, "Month must look like 2027-01")
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    if end > now():
        raise HTTPException(400, "That month has not finished yet")
    if await db.author_earnings.find_one({"kind": "pro_pool", "month": month}):
        raise HTTPException(409, "That month is already closed")
    reads = {}
    async for r in db.pro_reads.find({"month": month}, {"_id": 0}):
        reads.setdefault(r["guide_id"], {"n": 0, "authors": r["author_ids"]})["n"] += 1
    pool_by_cur: dict[str, int] = {}
    async for e in db.iap_ledger.find({"kind": "pro", "at": {"$gte": start, "$lt": end}}, {"_id": 0}):
        pool_by_cur[e["currency"]] = pool_by_cur.get(e["currency"], 0) + pro_pool_cents(int(e["gross_cents"]), e.get("fee_bps"))
    paid = []
    for cur, pool in pool_by_cur.items():
        per_guide = distribute_pool(pool, {g: v["n"] for g, v in reads.items()})
        for gid, cents in per_guide.items():
            for author_id, share in equal_shares(cents, reads[gid]["authors"]).items():
                if share > 0:
                    doc = {"id": make_id(), "kind": "pro_pool", "month": month, "guide_id": gid, "author_id": author_id,
                           "cents": share, "currency": cur, "status": "pending_payout", "created_at": now()}
                    await db.author_earnings.insert_one(doc)
                    paid.append({k: doc[k] for k in ("guide_id", "author_id", "cents", "currency")})
    return {"month": month, "pools": pool_by_cur, "payouts": paid}
