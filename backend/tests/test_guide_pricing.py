import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import guide_pricing as g


def test_split_standard_store_fee():
    s = g.iap_split(799)
    assert s["store_fee_cents"] == 240 and s["proceeds_cents"] == 559
    assert s["platform_cut_cents"] == 112 and s["author_cents"] == 447


def test_split_small_business_and_pro():
    assert g.iap_split(799, store_bps=1500)["author_cents"] == 543
    assert g.iap_split(799, author_is_pro=True)["author_cents"] == 514


def test_split_adds_up():
    for p in g.PRICE_TIERS_CENTS:
        s = g.iap_split(p)
        assert s["store_fee_cents"] + s["platform_cut_cents"] + s["author_cents"] == p


def test_product_ids():
    assert g.product_id_for(499) == "ca.urezource.app.guide.499"
    assert g.price_from_product("ca.urezource.app.guide.499") == 499
    assert g.price_from_product("ca.urezource.app.guide.123") is None
    assert g.price_from_product("ca.urezource.app.pro.monthly") is None


def test_pool_distribution_sums():
    out = g.distribute_pool(1000, {"a": 1, "b": 1, "c": 1})
    assert sum(out.values()) == 1000 and sorted(out.values()) == [333, 333, 334]
    assert g.distribute_pool(0, {"a": 1}) == {}
    assert g.distribute_pool(500, {}) == {}


def test_equal_shares():
    assert g.equal_shares(447, ["p", "c"]) == {"p": 224, "c": 223}


def test_pro_pool():
    assert g.pro_pool_cents(799) == 280
