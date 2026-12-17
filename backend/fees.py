"""uRezource fees (model v4), all amounts in integer cents.

Category rates: Guides 20%, services 18%, rentals 15%; Pro sellers pay a flat 8%.
The buyer pays 3% of the price as a service fee and the seller pays the rest of the rate.
Rentals add a $1.50 Trust & Protection fee. uRezource pays Stripe's processing fee.
"""
from __future__ import annotations

CATEGORY_BPS = {"guide": 2000, "service": 1800, "rental": 1500}
PRO_BPS = 800
BUYER_BPS = 300
PROTECTION_CENTS = 150
PROC_BPS, PROC_FIXED = 290, 30   # Stripe CA card estimate: 2.9% + 30 cents (used for reporting only)
PRO_PRICE_CENTS = 799
BOOST_PRICE_CENTS = 299
BOOST_DAYS = 7
STRIPE_MIN_CENTS = 50


def _pct(cents: int, bps: int) -> int:
    return (int(cents) * int(bps) + 5000) // 10000


def rate_bps(listing_type: str | None, pro: bool = False) -> int:
    return PRO_BPS if pro else CATEGORY_BPS.get(listing_type or "service", CATEGORY_BPS["service"])


def quote(price_cents: int, listing_type: str | None, pro: bool = False, tip_cents: int = 0) -> dict:
    """What the buyer pays, what uRezource keeps (application fee) and what the seller receives."""
    price, tip = int(price_cents), int(tip_cents)
    rate = rate_bps(listing_type, pro)
    buyer = _pct(price, min(BUYER_BPS, rate))
    total_fee = _pct(price, rate)
    seller = max(0, total_fee - buyer)
    protection = PROTECTION_CENTS if listing_type == "rental" and price > 0 else 0
    total = price + buyer + protection + tip
    return {
        "fee_model": "v4", "cut_bps": rate, "price_cents": price, "tip_cents": tip,
        "buyer_fee_cents": buyer, "seller_fee_cents": seller, "protection_cents": protection,
        "total_cents": total, "application_fee_cents": buyer + seller + protection,
        "net_cents": price - seller + tip,
    }


def processing_fee(total_cents: int) -> int:
    return 0 if total_cents <= 0 else _pct(total_cents, PROC_BPS) + PROC_FIXED
