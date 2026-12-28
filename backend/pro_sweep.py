"""Safety net for Pro bought in the phone app stores. A missed EXPIRATION notice from RevenueCat would otherwise leave
someone on Pro forever, so any store subscription that ran out more than 3 days ago is marked expired.
A renewal notice moves the expiry date forward, so paying members are never caught by this."""
from __future__ import annotations

import asyncio
from datetime import timedelta

from core import db, logger, now

GRACE = timedelta(days=3)
ACTIVE = {"$in": ["active", "trialing"]}


async def expire_lapsed() -> int:
    cutoff = now() - GRACE
    lapsed = {"subscription_source": "iap", "subscription_status": ACTIVE, "subscription_expires_at": {"$lte": cutoff}}
    ids = [u["id"] async for u in db.users.find(lapsed, {"_id": 0, "id": 1}).limit(200)]
    if not ids:
        return 0
    await db.users.update_many({**lapsed, "id": {"$in": ids}}, {"$set": {"subscription_status": "expired"}})
    done = [u["id"] async for u in db.users.find({"id": {"$in": ids}, "subscription_status": "expired"}, {"_id": 0, "id": 1})]
    if done:
        await db.listings.update_many({"provider_id": {"$in": done}}, {"$set": {"provider_pro": False}})
    return len(done)


async def sweep_loop(every_seconds: int = 6 * 3600) -> None:
    while True:
        try:
            n = await expire_lapsed()
            if n:
                logger.info(f"expired {n} lapsed store Pro subscriptions")
        except Exception as e:
            logger.error(f"pro sweep failed: {e}")
        await asyncio.sleep(every_seconds)
