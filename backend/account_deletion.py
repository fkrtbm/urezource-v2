"""Account deletion. Refuses while money is still moving; otherwise cancels open requests, stops website Pro charges
and erases personal data. A deleted account keeps only an id, a role, timestamps and links to payment records."""
from __future__ import annotations

import asyncio

import stripe
from fastapi import HTTPException

from core import STRIPE_CONFIGURED, db, logger, now

GONE = "Deleted user"
MONEY = ["paid", "awaiting_release", "releasing", "cancelling", "disputed"]
UNPAID = ["requested", "confirmed"]
KEEP = {"_id", "id", "role", "role_mode", "created_at", "token_version", "status", "display_name", "email",
        "deleted_at", "erased_at", "payment_refs"}
OWNED = ("favorites", "favorite_providers", "guide_bookmarks", "push_tokens", "password_resets", "user_sessions",
         "notifications", "twofa_challenges", "signup_codes", "saved_searches")


async def outstanding(user: dict) -> list[dict]:
    """Everything that must settle before this account can be erased."""
    uid = user["id"]
    out: list[dict] = []
    async for b in db.bookings.find({"status": {"$in": MONEY}, "$or": [{"customer_id": uid}, {"provider_id": uid}]},
                                    {"_id": 0, "id": 1, "listing_title": 1, "status": 1}).limit(50):
        out.append({"kind": "dispute" if b["status"] == "disputed" else "booking", "title": b.get("listing_title") or "Booking"})
    if await db.author_earnings.find_one({"author_id": uid, "status": {"$in": ["pending_payout", "paying"]}}):
        out.append({"kind": "earnings", "title": "Guide earnings waiting to be paid out"})
    if (user.get("subscription_source") == "iap" and user.get("subscription_status") in ("active", "trialing")
            and not user.get("cancel_at_period_end")):
        out.append({"kind": "subscription", "title": "Pro billed by Apple or Google"})
    return out


def _why(left: list[dict]) -> str:
    bookings = sum(1 for x in left if x["kind"] == "booking")
    disputes = sum(1 for x in left if x["kind"] == "dispute")
    parts = []
    if bookings:
        parts.append(f"{bookings} paid booking{'s' if bookings != 1 else ''} still waiting to be completed or paid out")
    if disputes:
        parts.append(f"{disputes} open dispute{'s' if disputes != 1 else ''}")
    if any(x["kind"] == "earnings" for x in left):
        parts.append("guide earnings that haven't been paid out yet (email support@urezource.ca)")
    if any(x["kind"] == "subscription" for x in left):
        parts.append("a Pro subscription billed by Apple or Google, which only you can cancel in your App Store or Google Play subscriptions")
    return "You can't delete your account yet: " + "; ".join(parts) + "."


async def cancel_open_bookings(user: dict) -> None:
    """Requests and unpaid bookings carry no money, so they are cancelled for the other person."""
    from routes.bookings import cancel_booking  # imported here: bookings imports a lot at load time
    uid = user["id"]
    rows = await db.bookings.find({"status": {"$in": UNPAID}, "$or": [{"customer_id": uid}, {"provider_id": uid}]},
                                  {"_id": 0, "id": 1}).to_list(200)
    for row in rows:
        try:
            await cancel_booking(row["id"], user)
        except HTTPException as e:
            logger.warning(f"cancel for deletion failed {row['id']}: {e.detail}")
            raise HTTPException(409, "Couldn't cancel one of your open bookings, so nothing was deleted. Please try again.")


async def cancel_stripe_pro(user: dict) -> None:
    """Stops website charges. Deletion doesn't go ahead unless this works."""
    cid = user.get("stripe_customer_id")
    if not (STRIPE_CONFIGURED and cid):
        return
    try:
        subs = await asyncio.to_thread(lambda: stripe.Subscription.list(customer=cid, status="all", limit=100))
        for s in subs.data:
            if s.status not in ("canceled", "incomplete_expired"):
                await asyncio.to_thread(stripe.Subscription.cancel, s.id)
    except stripe.StripeError as e:
        if getattr(e, "code", None) == "resource_missing":
            return
        logger.warning(f"pro cancel before deletion failed: {e}")
        raise HTTPException(502, "Couldn't cancel your Pro subscription, so nothing was deleted. Please try again.")


def _delete_photos(uid: str) -> None:
    from routes.uploads import R2_CONFIGURED, R2_BUCKET, _s3
    if not R2_CONFIGURED:
        return
    s3 = _s3()
    token = None
    while True:
        kw = {"Bucket": R2_BUCKET, "Prefix": f"listings/{uid}/"}
        if token:
            kw["ContinuationToken"] = token
        page = s3.list_objects_v2(**kw)
        for obj in page.get("Contents", []):
            s3.delete_object(Bucket=R2_BUCKET, Key=obj["Key"])
        if not page.get("IsTruncated"):
            break
        token = page.get("NextContinuationToken")


async def erase(user: dict) -> None:
    uid = user["id"]
    try:
        await asyncio.to_thread(_delete_photos, uid)
    except Exception as e:
        logger.warning(f"photo cleanup skipped for {uid}: {e}")
    if STRIPE_CONFIGURED and user.get("stripe_customer_id"):
        try:
            await asyncio.to_thread(stripe.Customer.delete, user["stripe_customer_id"])
        except stripe.StripeError as e:
            logger.info(f"stripe customer cleanup skipped for {uid}: {e}")

    await db.listings.update_many({"provider_id": uid}, {"$set": {"status": "deleted", "provider_name": GONE}})
    mine = [g["id"] async for g in db.guides.find({"author_id": uid}, {"_id": 0, "id": 1})]
    sold = set(await db.guide_purchases.distinct("guide_id", {"guide_id": {"$in": mine}, "status": "granted"})) if mine else set()
    unsold = [g for g in mine if g not in sold]
    if unsold:  # guides someone bought stay readable for the buyer; the rest are removed
        await db.guides.update_many({"id": {"$in": unsold}, "co_authors.0": {"$exists": False}},
                                    {"$set": {"status": "deleted", "deleted_at": now()}})
    await db.guides.update_many({"author_id": uid}, {"$set": {"author_name": GONE}})
    await db.guides.update_many({"co_authors.id": uid}, {"$pull": {"co_authors": {"id": uid}}})
    await db.bookings.update_many({"customer_id": uid}, {"$set": {"customer_name": GONE}})
    await db.bookings.update_many({"provider_id": uid}, {"$set": {"provider_name": GONE}})
    await db.reviews.update_many({"reviewer_id": uid}, {"$set": {"reviewer_name": GONE}})
    await db.conversations.update_many({"participant_ids": uid}, {"$set": {f"names.{uid}": GONE}})
    for coll in OWNED:
        await db[coll].delete_many({"user_id": uid})
    await db.favorite_providers.delete_many({"provider_id": uid})

    fresh = await db.users.find_one({"id": uid}) or {}
    await db.users.update_one({"id": uid}, {
        "$set": {"status": "deleted", "display_name": GONE, "email": f"deleted-{uid}@deleted.invalid",
                 "deleted_at": now(), "erased_at": now(),
                 "payment_refs": {"customer": fresh.get("stripe_customer_id"), "account": fresh.get("stripe_account_id")}},
        "$unset": {k: "" for k in fresh if k not in KEEP},
        "$inc": {"token_version": 1}})


async def request_deletion(user: dict) -> None:
    left = await outstanding(user)
    if left:
        raise HTTPException(409, _why(left))
    await cancel_open_bookings(user)
    left = await outstanding(await db.users.find_one({"id": user["id"]}) or user)
    if left:
        raise HTTPException(409, _why(left))
    await cancel_stripe_pro(user)
    await erase(user)
