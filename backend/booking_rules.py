"""Pure booking rules: cancellation refunds, payout maths, rental days. No database or Stripe here."""
from __future__ import annotations

from datetime import date

RELEASE_HOURS = 48          # after the provider marks a booking done, the customer has this long to confirm or dispute
PAY_WINDOW_HOURS = 48       # an accepted booking must be paid within this time
REQUEST_EXPIRY_DAYS = 7     # unanswered requests expire
MAX_RENTAL_DAYS = 60
POLICY_HOURS = {"flexible": 24, "moderate": 72, "strict": 168}   # customer cancels at least this many hours ahead = full refund


def refund_for_cancel(policy: str | None, hours_before_start: float, total_cents: int, actor: str) -> int:
    """Provider or admin cancellations always refund in full; a customer's depend on the listing's policy."""
    if actor in ("provider", "admin"):
        return int(total_cents)
    need = POLICY_HOURS.get((policy or "flexible").lower(), POLICY_HOURS["flexible"])
    return int(total_cents) if hours_before_start >= need else 0


def payout_after_refund(net_cents: int, refund_cents: int) -> int:
    """A partial refund comes out of the seller's share; uRezource keeps its fees."""
    return max(0, int(net_cents) - max(0, int(refund_cents)))


def rental_days(start: date, end: date) -> int:
    days = (end - start).days + 1
    if days < 1:
        raise ValueError("The end date must not be before the start date")
    if days > MAX_RENTAL_DAYS:
        raise ValueError(f"Rentals can be at most {MAX_RENTAL_DAYS} days")
    return days
