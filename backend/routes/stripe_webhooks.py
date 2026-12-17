"""Stripe webhooks. Two endpoints because Stripe signs platform events and Connect events with different secrets."""
from __future__ import annotations

import os

import stripe
from fastapi import APIRouter, HTTPException, Request

from core import db, logger, now, STRIPE_WEBHOOK_SECRET
from routes.bookings import mark_paid
from routes.payouts import sync_account
from services import create_notification

router = APIRouter(tags=["webhooks"])


async def _handle(request: Request, secret: str) -> dict:
    if not secret:
        raise HTTPException(503, "Webhook not configured")
    payload = await request.body()
    try:
        event = stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""), secret)
    except Exception:
        raise HTTPException(400, "Invalid signature")
    obj = event["data"]["object"]
    etype = event["type"]
    if await db.stripe_events.find_one({"_id": event["id"]}):
        return {"ok": True, "duplicate": True}

    if etype == "payment_intent.succeeded":
        await mark_paid(obj)
    elif etype == "payment_intent.payment_failed":
        booking_id = (obj.get("metadata") or {}).get("booking_id")
        b = await db.bookings.find_one({"id": booking_id}) if booking_id else None
        if b:
            await create_notification(user_id=b["customer_id"], kind="booking", title="Payment failed",
                                      body="Your card was declined. Try another card.", link=f"/(app)/booking/{b['id']}")
    elif etype == "charge.dispute.created":
        b = await db.bookings.find_one({"charge_id": obj.get("charge")})
        if b:
            released = b["status"] == "completed"
            await db.bookings.update_one({"id": b["id"]}, {"$set": {
                "chargeback": True, "chargeback_after_release": released, "chargeback_at": now(),
                **({} if released else {"status": "disputed"})}})
            logger.error(f"chargeback on booking {b['id']} (already released: {released})")
    elif etype == "account.updated":
        user = await db.users.find_one({"stripe_account_id": obj.get("id")})
        if user:
            await sync_account(user["id"], obj)
    await db.stripe_events.insert_one({"_id": event["id"], "type": etype, "created_at": now()})  # after success, so failures are retried
    return {"ok": True}


@router.post("/webhooks/stripe")
async def stripe_platform_webhook(request: Request):
    return await _handle(request, STRIPE_WEBHOOK_SECRET)


@router.post("/webhooks/stripe-connect")
async def stripe_connect_webhook(request: Request):
    return await _handle(request, os.environ.get("STRIPE_CONNECT_WEBHOOK_SECRET", ""))
