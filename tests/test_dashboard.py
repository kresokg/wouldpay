"""Branch dashboard and pain map."""

from wouldpay import dashboard
from wouldpay.brain.money import Evidence
from wouldpay.config import BRANCH_PACKS
from wouldpay.models import Idea, Post


def idea(iid, title, branches, total=50, trend="", money=(), market=None):
    p = Post(uid=iid, source="hn", community="x", title=title, text="", score=0, num_comments=0, created_utc=0, url="")
    return Idea(id=iid, label=title, posts=[p], total=total, branches=list(branches), trend=trend,
                money_proof=[Evidence(lv, "x") for lv in money], market=market or {})


IDEAS = [
    idea("1", "Table booking no-shows are killing us", ["restaurants"], 80, "Growing", ["verified"],
         {"found": 4, "sweet_spot": True}),
    idea("2", "Tracking food cost by hand in Excel", ["restaurants"], 60, money=["claimed"]),
    idea("3", "Staff shift swaps over WhatsApp", ["restaurants"], 40, market={"found": 2}),
    idea("4", "Something unrelated about our vibes", ["restaurants"], 10),
    idea("5", "Invoices for plumbers", ["trades"], 70),
]


def test_job_rules_and_branch_extras():
    assert dashboard.job_of(IDEAS[0], "restaurants") == "Bookings and scheduling"
    assert dashboard.job_of(IDEAS[1], "restaurants") == "Inventory and orders"  # restaurant extra: "food cost"
    assert dashboard.job_of(IDEAS[1], "") == "Reports and data"  # without the extra, "excel" wins
    assert dashboard.job_of(IDEAS[3]) == dashboard.OTHER


def test_pain_map_other_last():
    rows = dashboard.pain_map(IDEAS, "restaurants")
    assert rows[-1]["job"] == "Other" and sum(r["ideas"] for r in rows) == 4


def test_branch_stats():
    rows = {r["id"]: r for r in dashboard.branch_stats(IDEAS, BRANCH_PACKS, ["restaurants", "law"])}
    r = rows["restaurants"]
    assert (r["ideas"], r["growing"], r["sweet_spots"], r["checked"], r["avg_competitors"]) == (4, 1, 1, 2, 3.0)
    assert r["money_levels"]["verified"] == 1 and r["money_strength"] == round((3 + 1) / 4, 2)
    assert [t["id"] for t in r["top"]] == ["1", "2", "3"]
    assert rows["law"]["ideas"] == 0 and rows["law"]["on"]  # on but empty: still listed
    assert "salons" not in rows and rows["trades"]["on"] is False
