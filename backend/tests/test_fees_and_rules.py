import os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
import fees
import booking_rules as r


def test_service_quote():
    q = fees.quote(5000, "service")
    assert (q["buyer_fee_cents"], q["seller_fee_cents"], q["total_cents"]) == (150, 750, 5150)
    assert (q["application_fee_cents"], q["net_cents"]) == (900, 4250)


def test_rental_quote_has_protection_fee():
    q = fees.quote(2000, "rental")
    assert (q["buyer_fee_cents"], q["seller_fee_cents"], q["protection_cents"]) == (60, 240, 150)
    assert (q["total_cents"], q["application_fee_cents"], q["net_cents"]) == (2210, 450, 1760)


def test_pro_quote_and_tip():
    q = fees.quote(5000, "service", pro=True, tip_cents=500)
    assert (q["cut_bps"], q["buyer_fee_cents"], q["seller_fee_cents"]) == (800, 150, 250)
    assert (q["total_cents"], q["net_cents"]) == (5650, 5250)


def test_money_adds_up():
    for price in (0, 1, 99, 500, 1999, 12345):
        for kind in ("service", "rental"):
            for pro in (False, True):
                q = fees.quote(price, kind, pro, tip_cents=137)
                assert q["total_cents"] == q["net_cents"] + q["application_fee_cents"]
                assert q["net_cents"] >= 0


def test_free_has_no_fees():
    q = fees.quote(0, "rental")
    assert q["total_cents"] == 0 and q["application_fee_cents"] == 0


def test_cancel_refunds():
    assert r.refund_for_cancel("flexible", 30, 5150, "customer") == 5150
    assert r.refund_for_cancel("flexible", 10, 5150, "customer") == 0
    assert r.refund_for_cancel("strict", 100, 5150, "customer") == 0
    assert r.refund_for_cancel("strict", 10, 5150, "provider") == 5150
    assert r.refund_for_cancel("weird", 30, 100, "customer") == 100


def test_payout_after_refund():
    assert r.payout_after_refund(4250, 1000) == 3250
    assert r.payout_after_refund(4250, 9999) == 0


def test_rental_days():
    assert r.rental_days(date(2027, 1, 1), date(2027, 1, 1)) == 1
    assert r.rental_days(date(2027, 1, 1), date(2027, 1, 7)) == 7
    with pytest.raises(ValueError):
        r.rental_days(date(2027, 1, 5), date(2027, 1, 1))
    with pytest.raises(ValueError):
        r.rental_days(date(2027, 1, 1), date(2027, 6, 1))
