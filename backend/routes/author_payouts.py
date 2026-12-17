"""Author earnings (Guide sales and the monthly Pro pool) and paying them out through Stripe Connect.

Guide and Pro money is collected by Apple, Google or Stripe, not by this API. A Transfer here moves money out of the
uRezource Stripe balance, so that balance must hold enough funds before a payout run (see docs/LAUNCH.md).
"""
from __future__ import annotations

import asyncio

import stripe
from fastapi import APIRouter, Depends, HTTPException

from core import db, logger, now, make_id, get_current_user, require_admin, STRIPE_CONFIGURED
from services import create_notification

router = APIRouter(tags=["author-payouts"])

MIN_PAYOUT_CENTS = 1000   # authors are paid once they have at least $10 pending, to keep transfer counts down


@router.get("/my/earnings")
async def my_earnings(user: dict = Depends(get_current_user)):
    rows = await db.author_earnings.find({"author_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(5000)

    def total(status: str) -> int:
        return sum(int(r["cents"]) for r in rows if r["status"] == status)

    return {"pending_cents": total("pending_payout"), "paid_cents": total("paid"), "min_payout_cents": MIN_PAYOUT_CENTS,
            "payouts_enabled": bool(user.get("payouts_enabled")), "items": rows[:50]}


async def run_author_payouts() -> dict:
    rows = await db.author_earnings.find({"status": "pending_payout"}, {"_id": 0}).to_list(5000)
    groups: dict[tuple, list] = {}
    for r in rows:
        groups.setdefault((r["author_id"], str(r["currency"]).upper()), []).append(r)
    paid, skipped = [], []
    for (author_id, cur), items in groups.items():
        total = sum(int(i["cents"]) for i in items)
        author = await db.users.find_one({"id": author_id})
        if not author or author.get("status") == "deleted" or not author.get("payouts_enabled") or not author.get("stripe_account_id"):
            skipped.append({"author_id": author_id, "currency": cur, "cents": total, "reason": "payouts_not_set_up"})
            continue
        if total < MIN_PAYOUT_CENTS:
            skipped.append({"author_id": author_id, "currency": cur, "cents": total, "reason": "below_minimum"})
            continue
        batch = make_id()
        await db.author_earnings.update_many({"id": {"$in": [i["id"] for i in items]}, "status": "pending_payout"},
                                             {"$set": {"status": "paying", "batch_id": batch}})
        claimed = await db.author_earnings.find({"batch_id": batch, "status": "paying"}, {"_id": 0}).to_list(5000)
        amount = sum(int(c["cents"]) for c in claimed)
        if amount <= 0:
            continue
        try:
            tr = await asyncio.to_thread(lambda: stripe.Transfer.create(
                amount=amount, currency=cur.lower(), destination=author["stripe_account_id"],
                metadata={"batch_id": batch, "author_id": author_id}, idempotency_key=f"author-payout-{batch}"))
        except Exception as e:
            logger.error(f"author payout failed for {author_id}: {e}")
            await db.author_earnings.update_many({"batch_id": batch, "status": "paying"},
                                                 {"$set": {"status": "pending_payout", "batch_id": None, "payout_error": str(e)[:300]}})
            skipped.append({"author_id": author_id, "currency": cur, "cents": amount, "reason": "transfer_failed"})
            continue
        await db.author_earnings.update_many({"batch_id": batch, "status": "paying"},
                                             {"$set": {"status": "paid", "paid_at": now(), "transfer_id": tr["id"]}})
        await create_notification(user_id=author_id, kind="payout", title="Earnings sent",
                                  body=f"${amount / 100:.2f} from your guides is on its way to your Stripe account.")
        paid.append({"author_id": author_id, "currency": cur, "cents": amount, "transfer_id": tr["id"]})
    return {"paid": paid, "skipped": skipped}


@router.post("/admin/author-payouts/run")
async def run_payouts_now(admin: dict = Depends(require_admin)):
    if not STRIPE_CONFIGURED:
        raise HTTPException(503, "Payments are not available yet")
    return await run_author_payouts()
