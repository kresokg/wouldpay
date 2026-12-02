"""Price suggestion and demand vs supply."""

from wouldpay import pipeline
from wouldpay.brain import pricing
from wouldpay.models import Idea, Post

CHECK = {"competitors": [
    {"name": "A", "kind": "product", "prices": ["$9/mo", "from $19 per user"]},
    {"name": "B", "kind": "product", "prices": ["$49/month", "$588/year"]},
    {"name": "G2", "kind": "review site", "prices": ["$999/mo"]},  # comparison pages are not prices
    {"name": "C", "kind": "product", "prices": ["$5M raised", "free plan"]},
], "apps": [{"name": "X", "price": 4.99, "ratings": 5000}, {"name": "Y", "price": 0, "ratings": 10}]}


def test_monthly_prices():
    assert pricing.monthly("$29/mo") == 29 and pricing.monthly("$290/year") == 24.17
    assert pricing.monthly("from $9 per user") == 9 and pricing.monthly("$5M raised") is None
    assert pricing.nice(27.5) == 29 and pricing.nice(10) == 9


def test_suggest_range_and_tiers():
    s = pricing.suggest(CHECK, ["$500 fixed"])
    assert s["monthly_prices"] == [9, 19, 49, 49]
    assert s["most_charge"] == "most charge $15 to $49 a month"
    assert [t["usd_month"] for t in s["tiers"]] == [15, 29, 49]
    assert "4.99" in s["apps"] and "$500 fixed" in s["built_for"]
    assert pricing.suggest(None) == {} and pricing.suggest({"competitors": [], "apps": []}) == {}
    one = pricing.suggest({"competitors": [{"kind": "product", "prices": ["$29/mo"]}]})
    assert "one competitor" in one["most_charge"] and "tiers" not in one


def test_market_sweet_spot():
    few = {"competitors": [{"kind": "product", "prices": ["$9/mo"]}], "apps": []}
    many = {"competitors": [{"kind": "product", "prices": ["$49/mo"]}] * 8, "apps": []}
    assert pricing.market(4, "", few)["sweet_spot"] is True
    assert pricing.market(2, "Growing", few)["sweet_spot"] is True  # Growing adds 1 to demand
    assert pricing.market(4, "", many) == {**pricing.market(4, "", many), "sweet_spot": False, "label": "Crowded"}
    assert pricing.market(5, "", None) == {}


def test_sweet_spot_sort_and_filter():
    p = Post(uid="a", source="hn", community="x", title="t", text="", score=0, num_comments=0, created_utc=0, url="")
    a = Idea(id="a", label="a", posts=[p], total=90)
    b = Idea(id="b", label="b", posts=[p], total=10, market={"sweet_spot": True, "gap": 2})
    assert pipeline.filter_ideas([a, b], sort_by="sweet_spot")[0] is b
    assert pipeline.filter_ideas([a, b], sweet_only=True) == [b]
