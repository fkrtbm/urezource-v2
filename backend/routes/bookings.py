"""Bookings: request, accept, pay (Stripe), complete, release payout, cancel/refund, dispute.

Money flow: the customer's card is charged on the platform account (separate charges and transfers). Funds stay
with uRezource until the booking is complete; then a Transfer to the seller's Express account releases the
seller's share (`net_cents`). Refunds before release are plain refunds of the charge, so nothing needs reversing.
"""
from __future__ import annotations

import asyncio
import os
from datetime import date, datetime, timedelta, timezone
from typing import List, Literal, Optional

import stripe
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import availability
import campus
import fees
import booking_rules as rules
from core import db, logger, now, as_utc, make_id, strip_id, get_current_user, get_optional_user, require_admin, STRIPE_CONFIGURED
from routes.listings import is_pro_user, payout_ready
from services import create_notification
from trust import is_limited, is_blocked_between, guard_text, NEW_MAX_BOOKING_CENTS

router = APIRouter(tags=["bookings"])

ACTIVE_FOR_CANCEL = ("requested", "confirmed", "paid")


class BookingIn(BaseModel):
    listing_id: str
    scheduled_at: Optional[str] = Field(default=None, max_length=40)            # services: ISO date-time
    start_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")   # rentals
    end_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    package_tier: Optional[Literal["basic", "standard", "premium"]] = None
    notes: Optional[str] = Field(default=None, max_length=1000)
    answers: List[str] = Field(default_factory=list, max_length=5)


class PayIn(BaseModel):
    tip_cents: int = Field(default=0, ge=0, le=50_000)


class DisputeIn(BaseModel):
    reason: str = Field(min_length=1, max_length=40)
    note: Optional[str] = Field(default=None, max_length=2000)


class ResolveIn(BaseModel):
    action: Literal["release", "refund_full", "refund_partial"]
    refund_cents: Optional[int] = Field(default=None, ge=1)
    note: Optional[str] = Field(default=None, max_length=1000)


class AvailabilityIn(BaseModel):
    tz: str = availability.DEFAULT_TZ
    weekly: dict = Field(default_factory=dict)
    days_off: List[str] = Field(default_factory=list, max_length=200)


async def _stripe(fn, *args, **kwargs):
    return await asyncio.to_thread(lambda: fn(*args, **kwargs))


def _need_stripe() -> None:
    if not STRIPE_CONFIGURED:
        raise HTTPException(503, "Payments are not available yet")


def _parse_when(raw: str) -> datetime:
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, "Invalid date or time")
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def price_booking(listing: dict, body: BookingIn) -> dict:
    """Price and timing for a booking request. Rentals are priced per day (inclusive of both dates)."""
    base = int(listing["price_cents"])
    if body.package_tier:
        pkg = next((p for p in (listing.get("packages") or []) if p.get("tier") == body.package_tier), None)
        if not pkg:
            raise HTTPException(400, "That package does not exist on this listing")
        base = int(pkg["price_cents"])
    if listing["listing_type"] == "rental":
        if not (body.start_date and body.end_date):
            raise HTTPException(400, "Choose rental start and end dates")
        try:
            start, end = date.fromisoformat(body.start_date), date.fromisoformat(body.end_date)
            days = rules.rental_days(start, end)
        except ValueError as e:
            raise HTTPException(400, str(e) if "rental" in str(e).lower() or "end date" in str(e).lower() else "Invalid date")
        start_at = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
        out = {"price_cents": base * days, "start_at": start_at, "rental_days": days}
    else:
        if not body.scheduled_at:
            raise HTTPException(400, "Choose a date and time")
        start_at = _parse_when(body.scheduled_at)
        out = {"price_cents": base, "start_at": start_at, "rental_days": None}
    if out["start_at"] <= now():
        raise HTTPException(400, "Pick a time in the future")
    return out


async def _check_slot(provider: dict, listing: dict, priced: dict, start_date: Optional[str], end_date: Optional[str]) -> Optional[int]:
    """Hours, days off and overlap checks. Returns the service length in minutes (None for rentals)."""
    minutes = availability.minutes_for(listing) if listing["listing_type"] == "service" else None
    availability.assert_bookable(provider, listing["listing_type"], priced["start_at"], start_date, end_date,
                                 minutes or availability.DEFAULT_MINUTES)
    if minutes:
        await availability.assert_free(provider["id"], priced["start_at"], minutes)
    return minutes


async def _get_booking(booking_id: str, user: dict, roles=("customer", "provider")) -> dict:
    b = await db.bookings.find_one({"id": booking_id})
    if not b:
        raise HTTPException(404, "Booking not found")
    allowed = (("customer" in roles and b["customer_id"] == user["id"]) or
               ("provider" in roles and b["provider_id"] == user["id"]) or user.get("role") == "admin")
    if not allowed:
        raise HTTPException(404, "Booking not found")
    return b


def _link(b: dict) -> str:
    return f"/(app)/booking/{b['id']}"


@router.get("/me/availability")
async def get_availability(user: dict = Depends(get_current_user)):
    return {**availability.empty(), **(user.get("availability") or {}), "zones": availability.ZONES}


@router.put("/me/availability")
async def set_availability(body: AvailabilityIn, user: dict = Depends(get_current_user)):
    """Saves weekly hours and days off. An empty schedule means open any time."""
    av = availability.clean(body.model_dump())
    await db.users.update_one({"id": user["id"]}, {"$set": {"availability": av}})
    return {**av, "zones": availability.ZONES}


@router.get("/bookings/quote")
async def quote_booking(listing_id: str, package_tier: Optional[str] = None, start_date: Optional[str] = None,
                        end_date: Optional[str] = None, scheduled_at: Optional[str] = None, tip_cents: int = 0,
                        viewer: Optional[dict] = Depends(get_optional_user)):
    listing = await db.listings.find_one({"id": listing_id, "status": "active"}, {"_id": 0})
    if not listing:
        raise HTTPException(404, "Listing not found")
    campus.assert_unlocked(viewer, listing)
    body = BookingIn(listing_id=listing_id, package_tier=package_tier, start_date=start_date, end_date=end_date,
                     scheduled_at=scheduled_at)
    priced = price_booking(listing, body)
    provider = await db.users.find_one({"id": listing["provider_id"]})
    if provider:   # so "See total" already says if the time doesn't fit
        await _check_slot(provider, listing, priced, start_date, end_date)
    q = fees.quote(priced["price_cents"], listing["listing_type"], is_pro_user(provider), max(0, tip_cents))
    return {**q, "rental_days": priced["rental_days"], "currency": listing.get("currency", "cad")}


@router.post("/bookings")
async def create_booking(body: BookingIn, user: dict = Depends(get_current_user)):
    listing = await db.listings.find_one({"id": body.listing_id, "status": "active"}, {"_id": 0})
    if not listing:
        raise HTTPException(404, "Listing not found")
    if listing["provider_id"] == user["id"]:
        raise HTTPException(400, "You can't book your own listing")
    campus.assert_unlocked(user, listing)
    if await is_blocked_between(user["id"], listing["provider_id"]):
        raise HTTPException(403, "You can't book this listing")
    await guard_text(user["id"], "booking", body.notes, " ".join(body.answers))
    priced = price_booking(listing, body)
    price = priced["price_cents"]
    if price > 0 and fees.quote(price, listing["listing_type"])["total_cents"] < fees.STRIPE_MIN_CENTS:
        raise HTTPException(400, "That amount is too small to charge")
    if price > 0 and is_limited(user) and price > NEW_MAX_BOOKING_CENTS:
        raise HTTPException(403, "New or unverified accounts can book up to $150. Verify your school email to book more.")
    provider = await db.users.find_one({"id": listing["provider_id"], "status": {"$ne": "deleted"}})
    if not provider:
        raise HTTPException(404, "Listing not found")
    minutes = await _check_slot(provider, listing, priced, body.start_date, body.end_date)
    if price > 0 and STRIPE_CONFIGURED and not payout_ready(provider):
        raise HTTPException(409, "This seller can't take payments yet")
    q = fees.quote(price, listing["listing_type"], is_pro_user(provider))
    doc = {
        "id": make_id(), "status": "requested", "listing_id": listing["id"], "listing_title": listing["title"],
        "listing_type": listing["listing_type"], "currency": listing.get("currency", "cad"),
        "provider_id": provider["id"], "provider_name": provider["display_name"],
        "customer_id": user["id"], "customer_name": user["display_name"],
        "amount_cents": price, **{k: v for k, v in q.items() if k not in ("price_cents",)},
        "package_tier": body.package_tier, "rental_days": priced["rental_days"],
        "scheduled_at": body.scheduled_at, "start_date": body.start_date, "end_date": body.end_date,
        "start_at": priced["start_at"], "duration_minutes": minutes, "notes": body.notes, "answers": body.answers,
        "cancellation_policy": listing.get("cancellation_policy") or "flexible",
        "created_at": now(), "expires_at": now() + timedelta(days=rules.REQUEST_EXPIRY_DAYS),
    }
    await db.bookings.insert_one(doc)
    await create_notification(user_id=provider["id"], kind="booking", title="New booking request",
                              body=f'{user["display_name"]} wants to book "{listing["title"][:60]}"',
                              link=_link(doc), meta={"booking_id": doc["id"]})
    return strip_id(doc)


@router.get("/bookings")
async def my_bookings(role: Literal["customer", "provider"] = "customer", user: dict = Depends(get_current_user)):
    field = "customer_id" if role == "customer" else "provider_id"
    return await db.bookings.find({field: user["id"]}, {"_id": 0}).sort("created_at", -1).limit(200).to_list(200)


@router.get("/bookings/{booking_id}")
async def get_booking(booking_id: str, user: dict = Depends(get_current_user)):
    return strip_id(await _get_booking(booking_id, user))


@router.post("/bookings/{booking_id}/accept")
async def accept_booking(booking_id: str, user: dict = Depends(get_current_user)):
    b = await _get_booking(booking_id, user, roles=("provider",))
    if b["listing_type"] == "service" and b["status"] == "requested":   # another request may have been accepted meanwhile
        await availability.assert_free(b["provider_id"], b["start_at"],
                                       int(b.get("duration_minutes") or availability.DEFAULT_MINUTES), exclude_id=b["id"])
    res = await db.bookings.update_one({"id": b["id"], "status": "requested"}, {"$set": {
        "status": "confirmed", "confirmed_at": now(), "pay_by": now() + timedelta(hours=rules.PAY_WINDOW_HOURS)}})
    if not res.modified_count:
        raise HTTPException(409, "This request can no longer be accepted")
    await create_notification(user_id=b["customer_id"], kind="booking", title="Booking accepted",
                              body="Pay now to lock it in." if b["amount_cents"] > 0 else "You're all set.",
                              link=_link(b), meta={"booking_id": b["id"]})
    return {"ok": True, "status": "confirmed"}


@router.post("/bookings/{booking_id}/decline")
async def decline_booking(booking_id: str, user: dict = Depends(get_current_user)):
    b = await _get_booking(booking_id, user, roles=("provider",))
    res = await db.bookings.update_one({"id": b["id"], "status": "requested"}, {"$set": {"status": "declined", "declined_at": now()}})
    if not res.modified_count:
        raise HTTPException(409, "This request can no longer be declined")
    await create_notification(user_id=b["customer_id"], kind="booking", title="Booking declined",
                              body=f'"{b["listing_title"][:60]}" was declined.', link=_link(b), meta={"booking_id": b["id"]})
    return {"ok": True, "status": "declined"}


@router.post("/bookings/{booking_id}/pay")
async def pay_booking(booking_id: str, body: PayIn, user: dict = Depends(get_current_user)):
    """Create (or update) the PaymentIntent. The app confirms it with Stripe's payment sheet / Elements."""
    _need_stripe()
    b = await _get_booking(booking_id, user, roles=("customer",))
    if b["status"] != "confirmed" or b["amount_cents"] <= 0:
        raise HTTPException(409, "This booking isn't waiting for payment")
    if as_utc(b.get("pay_by")) and as_utc(b["pay_by"]) < now():
        await db.bookings.update_one({"id": b["id"], "status": "confirmed"}, {"$set": {"status": "expired"}})
        raise HTTPException(410, "The payment window has passed. Please request the booking again.")
    provider = await db.users.find_one({"id": b["provider_id"]})
    if not provider or not payout_ready(provider) or not provider.get("stripe_account_id"):
        raise HTTPException(409, "This seller can't take payments right now")
    tip = min(body.tip_cents, b["amount_cents"])
    q = fees.quote(b["amount_cents"], b["listing_type"], b["cut_bps"] == fees.PRO_BPS, tip)
    q_fields = {k: q[k] for k in ("tip_cents", "total_cents", "application_fee_cents", "net_cents")}
    meta = {"booking_id": b["id"], "provider_id": b["provider_id"], "customer_id": b["customer_id"]}
    pi_id = b.get("payment_intent_id")
    if pi_id:
        pi = await _stripe(stripe.PaymentIntent.modify, pi_id, amount=q["total_cents"])
    else:
        pi = await _stripe(
            stripe.PaymentIntent.create, amount=q["total_cents"], currency=b["currency"],
            automatic_payment_methods={"enabled": True}, transfer_group=f"booking_{b['id']}",
            receipt_email=user["email"], description=f'uRezource: {b["listing_title"]}'[:200], metadata=meta,
            idempotency_key=f"pi-{b['id']}")
    await db.bookings.update_one({"id": b["id"]}, {"$set": {**q_fields, "payment_intent_id": pi["id"]}})
    return {"client_secret": pi["client_secret"], "payment_intent_id": pi["id"], "total_cents": q["total_cents"],
            "publishable_key": os.environ.get("STRIPE_PUBLISHABLE_KEY", "")}


async def mark_paid(payment_intent: dict) -> None:
    """Called by the Stripe webhook when a PaymentIntent succeeds."""
    booking_id = (payment_intent.get("metadata") or {}).get("booking_id")
    if not booking_id:
        return
    paid_ok = int(payment_intent.get("amount_received") or 0)
    b = await db.bookings.find_one({"id": booking_id})
    if not b:
        return
    if paid_ok != int(b["total_cents"]):
        logger.error(f"booking {booking_id}: paid {paid_ok} but expected {b['total_cents']}")
        await db.bookings.update_one({"id": booking_id}, {"$set": {"payment_mismatch": True}})
    res = await db.bookings.update_one({"id": booking_id, "status": "confirmed"}, {"$set": {
        "status": "paid", "paid_at": now(), "paid_cents": paid_ok, "charge_id": payment_intent.get("latest_charge")}})
    if not res.modified_count and b["status"] in ("expired", "cancelled", "declined"):
        # Paid after the booking was closed: give the money back.
        await _refund({**b, "payment_intent_id": payment_intent.get("id")}, paid_ok, "paid_after_close")
        await db.bookings.update_one({"id": booking_id}, {"$set": {"late_payment_refunded_cents": paid_ok}})
        return
    if res.modified_count:
        await create_notification(user_id=b["provider_id"], kind="booking", title="Booking paid",
                                  body=f'{b["customer_name"]} paid for "{b["listing_title"][:60]}"', link=_link(b),
                                  meta={"booking_id": b["id"]})
        await create_notification(user_id=b["customer_id"], kind="booking", title="Payment received",
                                  body="Your payment is held by uRezource until the booking is complete.", link=_link(b),
                                  meta={"booking_id": b["id"]})


async def _refund(b: dict, cents: int, reason: str) -> None:
    if cents <= 0:
        return
    if not b.get("payment_intent_id"):
        raise HTTPException(409, "Nothing was charged for this booking")
    await _stripe(stripe.Refund.create, payment_intent=b["payment_intent_id"], amount=cents,
                  metadata={"booking_id": b["id"], "reason": reason}, idempotency_key=f"refund-{b['id']}-{cents}-{reason}")


async def release_payout(booking_id: str, allowed_from: tuple = ("awaiting_release",), payout_cents: Optional[int] = None,
                         extra: Optional[dict] = None) -> dict:
    """Move the seller's share to their Stripe account. Safe to call twice: the status claim and idempotency key stop doubles."""
    b = await db.bookings.find_one_and_update({"id": booking_id, "status": {"$in": list(allowed_from)}},
                                              {"$set": {"status": "releasing"}}, return_document=False)
    if not b:
        raise HTTPException(409, "This booking can't be released right now")
    prior = b["status"]
    amount = int(b["net_cents"] if payout_cents is None else payout_cents)
    try:
        transfer_id = None
        if amount > 0:
            provider = await db.users.find_one({"id": b["provider_id"]})
            if not provider or not provider.get("stripe_account_id") or not b.get("charge_id"):
                raise RuntimeError("seller has no connected account or the charge is missing")
            tr = await _stripe(stripe.Transfer.create, amount=amount, currency=b["currency"],
                               destination=provider["stripe_account_id"], source_transaction=b["charge_id"],
                               transfer_group=f"booking_{b['id']}", metadata={"booking_id": b["id"]},
                               idempotency_key=f"release-{b['id']}-{amount}")
            transfer_id = tr["id"]
    except Exception as e:
        await db.bookings.update_one({"id": b["id"], "status": "releasing"}, {"$set": {"status": prior, "release_error": str(e)[:300]}})
        logger.error(f"release failed for {b['id']}: {e}")
        raise HTTPException(502, "The payout could not be sent. It will be retried.")
    await db.bookings.update_one({"id": b["id"]}, {"$set": {
        "status": "completed", "released_at": now(), "payout_cents": amount, "transfer_id": transfer_id,
        "release_error": None, **(extra or {})}})
    if amount > 0:
        await create_notification(user_id=b["provider_id"], kind="booking", title="Payout sent",
                                  body=f"${amount / 100:.2f} is on its way to your Stripe account.", link=_link(b),
                                  meta={"booking_id": b["id"]})
    return {"ok": True, "payout_cents": amount}


@router.post("/bookings/{booking_id}/complete")
async def complete_booking(booking_id: str, user: dict = Depends(get_current_user)):
    """Provider marks the job done. The customer then has 48 hours to confirm or dispute before payout."""
    b = await _get_booking(booking_id, user, roles=("provider",))
    if as_utc(b["start_at"]) > now():
        raise HTTPException(409, "You can mark this done once it has started")
    if b["status"] == "confirmed" and b["amount_cents"] == 0:
        await db.bookings.update_one({"id": b["id"], "status": "confirmed"}, {"$set": {"status": "completed", "completed_at": now()}})
        return {"ok": True, "status": "completed"}
    res = await db.bookings.update_one({"id": b["id"], "status": "paid"}, {"$set": {
        "status": "awaiting_release", "completed_at": now(), "release_at": now() + timedelta(hours=rules.RELEASE_HOURS)}})
    if not res.modified_count:
        raise HTTPException(409, "This booking can't be marked done right now")
    await create_notification(user_id=b["customer_id"], kind="booking", title="Booking complete?",
                              body="Confirm it, or report a problem within 48 hours.", link=_link(b), meta={"booking_id": b["id"]})
    return {"ok": True, "status": "awaiting_release"}


@router.post("/bookings/{booking_id}/confirm")
async def confirm_booking(booking_id: str, user: dict = Depends(get_current_user)):
    """Customer is happy: release the payout now."""
    b = await _get_booking(booking_id, user, roles=("customer",))
    if b["status"] == "paid" and as_utc(b["start_at"]) <= now():
        await db.bookings.update_one({"id": b["id"], "status": "paid"}, {"$set": {"status": "awaiting_release", "completed_at": now()}})
    return await release_payout(b["id"])


@router.post("/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: str, user: dict = Depends(get_current_user)):
    b = await _get_booking(booking_id, user)
    if b["status"] not in ACTIVE_FOR_CANCEL:
        raise HTTPException(409, "This booking can't be cancelled")
    actor = "provider" if b["provider_id"] == user["id"] else "customer"
    if b["status"] != "paid":
        if b.get("payment_intent_id") and STRIPE_CONFIGURED:
            try:
                await _stripe(stripe.PaymentIntent.cancel, b["payment_intent_id"])
            except Exception as e:
                logger.warning(f"could not cancel PaymentIntent {b['payment_intent_id']}: {e}")
        res = await db.bookings.update_one({"id": b["id"], "status": b["status"]}, {"$set": {
            "status": "cancelled", "cancelled_at": now(), "cancelled_by": actor}})
        if not res.modified_count:
            raise HTTPException(409, "This booking changed. Please refresh.")
    else:
        hours = (as_utc(b["start_at"]) - now()).total_seconds() / 3600
        refund = rules.refund_for_cancel(b.get("cancellation_policy"), hours, b["total_cents"], actor)
        claim = await db.bookings.update_one({"id": b["id"], "status": "paid"}, {"$set": {"status": "cancelling"}})
        if not claim.modified_count:
            raise HTTPException(409, "This booking changed. Please refresh.")
        try:
            await _refund(b, refund, f"cancel_{actor}")
        except Exception:
            await db.bookings.update_one({"id": b["id"]}, {"$set": {"status": "paid"}})
            raise
        if refund > 0:
            await db.bookings.update_one({"id": b["id"]}, {"$set": {
                "status": "refunded", "refunded_cents": refund, "cancelled_at": now(), "cancelled_by": actor}})
        else:  # late customer cancellation: the seller keeps the booking value
            await db.bookings.update_one({"id": b["id"]}, {"$set": {
                "status": "awaiting_release", "cancelled_at": now(), "cancelled_by": actor, "cancelled_late": True,
                "release_at": now()}})
            await release_payout(b["id"])
    other = b["provider_id"] if actor == "customer" else b["customer_id"]
    await create_notification(user_id=other, kind="booking", title="Booking cancelled",
                              body=f'"{b["listing_title"][:60]}" was cancelled.', link=_link(b), meta={"booking_id": b["id"]})
    return {"ok": True}


@router.post("/bookings/{booking_id}/dispute")
async def dispute_booking(booking_id: str, body: DisputeIn, user: dict = Depends(get_current_user)):
    b = await _get_booking(booking_id, user, roles=("customer",))
    await guard_text(user["id"], "dispute", body.note)
    res = await db.bookings.update_one({"id": b["id"], "status": {"$in": ["paid", "awaiting_release"]}},
                                       {"$set": {"status": "disputed", "disputed_at": now(), "dispute_reason": body.reason,
                                                 "dispute_note": body.note}})
    if not res.modified_count:
        raise HTTPException(409, "This booking can't be disputed")
    await db.disputes.insert_one({"id": make_id(), "booking_id": b["id"], "customer_id": b["customer_id"],
                                  "provider_id": b["provider_id"], "reason": body.reason, "note": body.note,
                                  "status": "open", "created_at": now()})
    await create_notification(user_id=b["provider_id"], kind="booking", title="Booking disputed",
                              body="The customer reported a problem. uRezource will review it.", link=_link(b),
                              meta={"booking_id": b["id"]})
    return {"ok": True, "status": "disputed"}


@router.get("/admin/disputes")
async def list_disputes(admin: dict = Depends(require_admin)):
    return await db.disputes.find({"status": "open"}, {"_id": 0}).sort("created_at", 1).to_list(200)


@router.post("/admin/bookings/{booking_id}/resolve")
async def resolve_dispute(booking_id: str, body: ResolveIn, admin: dict = Depends(require_admin)):
    b = await db.bookings.find_one({"id": booking_id})
    if not b or b["status"] != "disputed":
        raise HTTPException(409, "This booking isn't in dispute")
    paid = int(b.get("paid_cents") or b["total_cents"])
    note = {"resolved_by": admin["id"], "resolution": body.action, "resolution_note": body.note, "resolved_at": now()}
    if body.action == "release":
        out = await release_payout(booking_id, allowed_from=("disputed",), extra=note)
    elif body.action == "refund_full":
        await _refund(b, paid, "dispute_full")
        await db.bookings.update_one({"id": booking_id}, {"$set": {"status": "refunded", "refunded_cents": paid, **note}})
        out = {"ok": True, "refunded_cents": paid}
    else:
        if not body.refund_cents or body.refund_cents >= paid:
            raise HTTPException(400, "A partial refund must be more than $0 and less than the amount paid")
        await _refund(b, body.refund_cents, "dispute_partial")
        await db.bookings.update_one({"id": booking_id}, {"$set": {"refunded_cents": body.refund_cents}})
        out = await release_payout(booking_id, allowed_from=("disputed",),
                                   payout_cents=rules.payout_after_refund(b["net_cents"], body.refund_cents), extra=note)
    await db.disputes.update_many({"booking_id": booking_id, "status": "open"}, {"$set": {"status": "resolved", **note}})
    for uid in (b["customer_id"], b["provider_id"]):
        await create_notification(user_id=uid, kind="booking", title="Dispute resolved",
                                  body="uRezource has reviewed this booking.", link=_link(b), meta={"booking_id": b["id"]})
    return out


async def run_maintenance() -> None:
    """Release payouts that are due and expire stale requests. Safe to run repeatedly."""
    due = await db.bookings.find({"status": "awaiting_release", "release_at": {"$lte": now()}}, {"_id": 0, "id": 1}).limit(50).to_list(50)
    for row in due:
        try:
            await release_payout(row["id"])
        except Exception as e:
            logger.warning(f"scheduled release failed for {row['id']}: {e}")
    await db.bookings.update_many({"status": "requested", "expires_at": {"$lte": now()}}, {"$set": {"status": "expired"}})
    await db.bookings.update_many({"status": "confirmed", "pay_by": {"$lte": now()}, "amount_cents": {"$gt": 0}},
                                  {"$set": {"status": "expired"}})


async def maintenance_loop(every_seconds: int = 600) -> None:
    while True:
        try:
            await run_maintenance()
        except Exception as e:
            logger.error(f"maintenance error: {e}")
        await asyncio.sleep(every_seconds)


@router.post("/admin/maintenance/run")
async def run_now(admin: dict = Depends(require_admin)):
    await run_maintenance()
    return {"ok": True}
