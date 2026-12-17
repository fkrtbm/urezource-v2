"""Seller payouts: Stripe Connect Express onboarding and account status."""
from __future__ import annotations

import asyncio

import stripe
from fastapi import APIRouter, Depends, HTTPException

from core import db, logger, now, get_current_user, PUBLIC_APP_URL, STRIPE_CONFIGURED
from routes.listings import sync_listing_visibility

router = APIRouter(tags=["payouts"])


def _require_stripe() -> None:
    if not STRIPE_CONFIGURED:
        raise HTTPException(503, "Payments are not available yet")


async def _call(fn, *args, **kwargs):
    return await asyncio.to_thread(lambda: fn(*args, **kwargs))


def account_ready(acct) -> bool:
    """A seller can be paid when Stripe says payouts are on and the transfers capability is active."""
    caps = acct.get("capabilities") or {}
    return bool(acct.get("payouts_enabled")) and caps.get("transfers") == "active"


async def sync_account(user_id: str, acct) -> bool:
    """Store the seller's Stripe status and publish or hide their paid listings when it changes."""
    ready = account_ready(acct)
    prev = await db.users.find_one({"id": user_id}, {"_id": 0, "payouts_enabled": 1})
    await db.users.update_one({"id": user_id}, {"$set": {
        "payouts_enabled": ready, "stripe_details_submitted": bool(acct.get("details_submitted")),
        "stripe_requirements_due": list((acct.get("requirements") or {}).get("currently_due") or []),
        "stripe_synced_at": now()}})
    if prev is not None and bool(prev.get("payouts_enabled")) != ready:
        await sync_listing_visibility(user_id, ready)
    return ready


@router.post("/payouts/onboard")
async def onboard(user: dict = Depends(get_current_user)):
    """Create the seller's Stripe Express account if needed and return the hosted onboarding link."""
    _require_stripe()
    acct_id = user.get("stripe_account_id")
    if not acct_id:
        # card_payments + transfers (the full service agreement) works for Canadian sellers and Canadian platforms.
        acct = await _call(stripe.Account.create, type="express", country="CA", email=user["email"],
                           business_type="individual", metadata={"user_id": user["id"]},
                           capabilities={"card_payments": {"requested": True}, "transfers": {"requested": True}},
                           idempotency_key=f"acct-{user['id']}")
        acct_id = acct["id"]
        await db.users.update_one({"id": user["id"]}, {"$set": {"stripe_account_id": acct_id}})
    base = PUBLIC_APP_URL.rstrip("/")
    link = await _call(stripe.AccountLink.create, account=acct_id, type="account_onboarding",
                       refresh_url=f"{base}/payouts/refresh", return_url=f"{base}/payouts/return")
    return {"url": link["url"]}


@router.get("/payouts/status")
async def payout_status(user: dict = Depends(get_current_user)):
    acct_id = user.get("stripe_account_id")
    if not acct_id or not STRIPE_CONFIGURED:
        return {"connected": False, "payouts_enabled": False, "requirements_due": []}
    acct = await _call(stripe.Account.retrieve, acct_id)
    ready = await sync_account(user["id"], acct)
    return {"connected": True, "payouts_enabled": ready, "details_submitted": bool(acct.get("details_submitted")),
            "requirements_due": list((acct.get("requirements") or {}).get("currently_due") or [])}


@router.get("/payouts/dashboard-link")
async def dashboard_link(user: dict = Depends(get_current_user)):
    _require_stripe()
    if not user.get("stripe_account_id"):
        raise HTTPException(400, "Set up payouts first")
    link = await _call(stripe.Account.create_login_link, user["stripe_account_id"])
    return {"url": link["url"]}
