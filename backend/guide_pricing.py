"""Paid Guides: in-app-purchase price tiers and revenue splits (all amounts in integer cents).

Guides are bought with one consumable IAP product per price tier (stores need a pre-created product ID, so there
cannot be one per user-written Guide). The server records ownership; the Guide is kept in `guide_purchases`.
"""
from __future__ import annotations

import os

APP_ID = "ca.urezource.app"
PRICE_TIERS_CENTS = (299, 499, 799, 999, 1499)
PRO_PRODUCT_PREFIX = f"{APP_ID}.pro"
GUIDE_PRODUCT_PREFIX = f"{APP_ID}.guide."

STORE_FEE_BPS = int(os.environ.get("STORE_FEE_BPS", "3000"))   # 3000 = standard 30%; set 1500 once in the 15% program
GUIDE_CUT_BPS = 2000    # uRezource's Guide rate (fees.CATEGORY_BPS["guide"]), taken from proceeds after the store fee
PRO_CUT_BPS = 800       # Pro authors: flat 8% (fees.PRO_BPS)
PRO_POOL_BPS = 5000     # share of Pro proceeds (after store fee) paid to authors as a monthly pool


def _pct(cents: int, bps: int) -> int:
    return (int(cents) * int(bps) + 5000) // 10000


def product_id_for(price_cents: int) -> str:
    if price_cents not in PRICE_TIERS_CENTS:
        raise ValueError("Unsupported Guide price")
    return f"{GUIDE_PRODUCT_PREFIX}{price_cents}"


def price_from_product(product_id: str) -> int | None:
    if not product_id.startswith(GUIDE_PRODUCT_PREFIX):
        return None
    try:
        cents = int(product_id[len(GUIDE_PRODUCT_PREFIX):])
    except ValueError:
        return None
    return cents if cents in PRICE_TIERS_CENTS else None


def iap_split(gross_cents: int, author_is_pro: bool = False, store_bps: int | None = None) -> dict:
    """Split one Guide sale: store fee first, then uRezource's cut of the proceeds, the rest to the author(s)."""
    store_fee = _pct(gross_cents, STORE_FEE_BPS if store_bps is None else store_bps)
    proceeds = gross_cents - store_fee
    cut = _pct(proceeds, PRO_CUT_BPS if author_is_pro else GUIDE_CUT_BPS)
    return {"gross_cents": gross_cents, "store_fee_cents": store_fee, "proceeds_cents": proceeds,
            "platform_cut_cents": cut, "author_cents": proceeds - cut}


def equal_shares(total_cents: int, ids: list[str]) -> dict[str, int]:
    """Split between co-authors; leftover cents go to the first id (the primary author)."""
    if not ids:
        return {}
    base, extra = divmod(int(total_cents), len(ids))
    return {i: base + (extra if n == 0 else 0) for n, i in enumerate(ids)}


def pro_pool_cents(pro_gross_cents: int, store_bps: int | None = None) -> int:
    proceeds = pro_gross_cents - _pct(pro_gross_cents, STORE_FEE_BPS if store_bps is None else store_bps)
    return _pct(proceeds, PRO_POOL_BPS)


def distribute_pool(pool_cents: int, reads: dict[str, int]) -> dict[str, int]:
    """Pay authors in proportion to unique Pro readers of their Guides (largest-remainder, so cents add up)."""
    total = sum(v for v in reads.values() if v > 0)
    if pool_cents <= 0 or total <= 0:
        return {}
    exact = {a: pool_cents * n / total for a, n in reads.items() if n > 0}
    out = {a: int(v) for a, v in exact.items()}
    left = pool_cents - sum(out.values())
    for a in sorted(exact, key=lambda k: (exact[k] - out[k], k), reverse=True)[:left]:
        out[a] += 1
    return out
