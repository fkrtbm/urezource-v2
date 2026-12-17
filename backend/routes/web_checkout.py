"""Buying Guides and Pro on the website with Stripe Checkout (the iPhone and Android apps use in-app purchases).

Uses its own webhook endpoint and signing secret (STRIPE_WEB_WEBHOOK_SECRET), separate from booking payments.
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from typing import Optional

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.errors import DuplicateKeyError

from core import db, logger, now, make_id, get_current_user, STRIPE_CONFIGURED, PUBLIC_APP_URL
from guide_pricing import PRICE_TIERS_CENTS, iap_split, equal_shares
from routes.iap import guide_access, _is_pro, _author_ids

router = APIRouter(tags=["web-checkout"])

WEB_FEE_BPS = 290          # Stripe's 2.9% (the fixed 30 cents is ignored in the split)
PRO_PRICE_CENTS = 799
PRO_STATUS = {"active": "active", "trialing": "trialing", "past_due": "past_due", "unpaid": "past_due",
              "canceled": "expired", "incomplete_expired": "expired"}


def _base() -> str:
    return PUBLIC_APP_URL.rstrip("/")


async def _stripe(fn, *args, **kwargs):
    return await asyncio.to_thread(lambda: fn(*args, **kwargs))


def _need_stripe() -> None:
    if not STRIPE_CONFIGURED:
        raise HTTPException(503, "Payments are not available yet")


@router.post("/guides/{guide_id}/checkout")
async def guide_checkout(guide_id: str, user: dict = Depends(get_current_user)):
    _need_stripe()
    guide = await db.guides.find_one({"id": guide_id, "status": "published", "sales_paused": {"$ne": True}}, {"_id": 0})
    if not guide:
        raise HTTPException(404, "Guide not found")
    price = int(guide.get("price_cents") or 0)
    if price not in PRICE_TIERS_CENTS:
        raise HTTPException(400, "This Guide is free or has an unsupported price")
    if await guide_access(guide, user) in ("author", "purchased"):
        raise HTTPException(409, "You already have access to this Guide")
    purchase = {"id": make_id(), "user_id": user["id"], "guide_id": guide_id, "product_id": None, "source": "stripe",
                "price_cents": price, "status": "pending", "created_at": now()}
    await db.guide_purchases.insert_one(dict(purchase))
    meta = {"purchase_id": purchase["id"], "guide_id": guide_id, "user_id": user["id"]}
    session = await _stripe(
        stripe.checkout.Session.create, mode="payment", customer_email=user["email"], client_reference_id=user["id"],
        line_items=[{"quantity": 1, "price_data": {"currency": "cad", "unit_amount": price,
                                                    "product_data": {"name": guide["title"][:120]}}}],
        success_url=f"{_base()}/guide/{guide_id}?paid=1", cancel_url=f"{_base()}/guide/{guide_id}", metadata=meta)
    return {"url": session["url"]}


@router.post("/pro/checkout")
async def pro_checkout(user: dict = Depends(get_current_user)):
    _need_stripe()
    if _is_pro(user):
        raise HTTPException(409, "You already have Pro")
    args: dict = {"customer": user["stripe_customer_id"]} if user.get("stripe_customer_id") else {"customer_email": user["email"]}
    session = await _stripe(
        stripe.checkout.Session.create, mode="subscription", client_reference_id=user["id"], **args,
        line_items=[{"quantity": 1, "price_data": {"currency": "cad", "unit_amount": PRO_PRICE_CENTS, "recurring": {"interval": "month"},
                                                    "product_data": {"name": "uRezource Pro"}}}],
        success_url=f"{_base()}/pro?subscribed=1", cancel_url=f"{_base()}/pro",
        metadata={"user_id": user["id"]}, subscription_data={"metadata": {"user_id": user["id"]}})
    return {"url": session["url"]}


@router.post("/pro/portal")
async def pro_portal(user: dict = Depends(get_current_user)):
    _need_stripe()
    if not user.get("stripe_customer_id"):
        raise HTTPException(409, "No website subscription to manage")
    session = await _stripe(stripe.billing_portal.Session.create, customer=user["stripe_customer_id"], return_url=f"{_base()}/pro")
    return {"url": session["url"]}


def _dt(ts) -> Optional[datetime]:
    return datetime.fromtimestamp(int(ts), tz=timezone.utc) if ts else None


async def _grant_guide(session: dict) -> None:
    meta = session.get("metadata") or {}
    purchase = await db.guide_purchases.find_one({"id": meta.get("purchase_id"), "status": "pending"})
    if not purchase:
        return
    guide = await db.guides.find_one({"id": purchase["guide_id"]})
    author = await db.users.find_one({"id": guide["author_id"]}) if guide else None
    gross = int(session.get("amount_total") or purchase["price_cents"])
    split = iap_split(gross, author_is_pro=_is_pro(author), store_bps=WEB_FEE_BPS)
    res = await db.guide_purchases.update_one({"id": purchase["id"], "status": "pending"}, {"$set": {
        "status": "granted", "granted_at": now(), "split": split, "currency": str(session.get("currency") or "cad").upper(),
        "store": "STRIPE", "checkout_session_id": session.get("id")}})
    if not res.modified_count or not guide:
        return
    for author_id, cents in equal_shares(split["author_cents"], _author_ids(guide)).items():
        await db.author_earnings.insert_one({
            "id": make_id(), "kind": "guide_sale", "purchase_id": purchase["id"], "guide_id": guide["id"], "author_id": author_id,
            "cents": cents, "currency": str(session.get("currency") or "cad").upper(), "status": "pending_payout", "created_at": now()})
    await db.guides.update_one({"id": guide["id"]}, {"$inc": {"purchases": 1}})


async def _find_user(customer: Optional[str], email: Optional[str], user_id: Optional[str] = None) -> Optional[dict]:
    if user_id:
        u = await db.users.find_one({"id": user_id})
        if u:
            return u
    if customer:
        u = await db.users.find_one({"stripe_customer_id": customer})
        if u:
            return u
    return await db.users.find_one({"email": email.lower()}) if email else None


async def _handle(event: dict) -> None:
    kind, obj = event["type"], event["data"]["object"]
    if kind == "checkout.session.completed":
        if obj.get("mode") == "payment" and obj.get("payment_status") == "paid":
            await _grant_guide(obj)
        elif obj.get("mode") == "subscription":
            user = await _find_user(obj.get("customer"), obj.get("customer_email"), (obj.get("metadata") or {}).get("user_id"))
            if user:
                await db.users.update_one({"id": user["id"]}, {"$set": {
                    "stripe_customer_id": obj.get("customer"), "stripe_subscription_id": obj.get("subscription"),
                    "subscription_tier": "pro", "subscription_status": "active", "subscription_source": "stripe",
                    "cancel_at_period_end": False}})
    elif kind == "invoice.paid":
        user = await _find_user(obj.get("customer"), obj.get("customer_email"))
        if not user:
            logger.warning(f"invoice.paid for unknown customer {obj.get('customer')}")
            return
        lines = (obj.get("lines") or {}).get("data") or []
        period_end = _dt((lines[0].get("period") or {}).get("end")) if lines else None
        await db.users.update_one({"id": user["id"]}, {"$set": {
            "stripe_customer_id": obj.get("customer") or user.get("stripe_customer_id"), "subscription_tier": "pro",
            "subscription_status": "active", "subscription_source": "stripe", "subscription_expires_at": period_end}})
        gross = int(obj.get("amount_paid") or 0)
        if gross > 0 and not await db.iap_ledger.find_one({"invoice_id": obj.get("id")}):
            await db.iap_ledger.insert_one({
                "id": make_id(), "kind": "pro", "invoice_id": obj.get("id"), "user_id": user["id"], "product_id": "stripe.pro.monthly",
                "gross_cents": gross, "fee_bps": WEB_FEE_BPS, "currency": str(obj.get("currency") or "cad").upper(),
                "store": "STRIPE", "at": now()})
    elif kind == "invoice.payment_failed":
        user = await _find_user(obj.get("customer"), obj.get("customer_email"))
        if user:
            await db.users.update_one({"id": user["id"]}, {"$set": {"subscription_status": "past_due"}})
    elif kind in ("customer.subscription.updated", "customer.subscription.deleted"):
        user = await _find_user(obj.get("customer"), None, (obj.get("metadata") or {}).get("user_id"))
        if user:
            status = "expired" if kind.endswith("deleted") else PRO_STATUS.get(obj.get("status"), "active")
            await db.users.update_one({"id": user["id"]}, {"$set": {
                "subscription_status": status, "cancel_at_period_end": bool(obj.get("cancel_at_period_end"))}})


@router.post("/webhooks/stripe-web")
async def stripe_web_webhook(request: Request):
    secret = os.environ.get("STRIPE_WEB_WEBHOOK_SECRET", "")
    if not secret:
        raise HTTPException(503, "Webhook not configured")
    payload = await request.body()
    try:
        event = stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""), secret)
    except Exception:
        raise HTTPException(400, "Invalid signature")
    try:
        await db.web_events.insert_one({"_id": event["id"], "type": event["type"], "created_at": now()})
    except DuplicateKeyError:
        return {"ok": True, "duplicate": True}
    await _handle(event)
    return {"ok": True}
