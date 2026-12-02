"""Money proof: TrustMRR (verified), listed prices, Upwork budgets, claims; scoring; privacy of stored data."""

import json
import time

import httpx

from wouldpay import pipeline
from wouldpay.brain import money
from wouldpay.brain.score import apply_money_proof
from wouldpay.config import Settings
from wouldpay.models import Idea, Post, Ratings
from wouldpay.sources import trustmrr
from wouldpay.store import Store

NOW = time.time()

API_PAGE = {"data": [
    {"name": "InvoiceNudge", "slug": "invoicenudge", "description": "Automatic invoice reminders for freelancers",
     "website": "invoicenudge.example", "category": "fintech", "xHandle": "some_founder", "country": "US",
     "revenue": {"last30Days": 1250000, "mrr": 1200000, "total": 9900000}, "customers": 300},
    {"name": "NoMoney", "description": "invoice reminders", "revenue": {}},
], "meta": {"total": 2, "page": 1, "limit": 10, "hasMore": False}}


def post(uid, title, text="", url="https://example.com/x", source="hn"):
    return Post(uid=uid, source=source, community="Ask HN", title=title, text=text, score=3, num_comments=1,
                created_utc=NOW, url=url)


def idea(title="Is there a tool for automatic invoice reminders?"):
    return Idea(id="hn:1", label=title, posts=[post("hn:1", title, "I'd pay for it")], categories=["finance"],
                ratings=Ratings(money=2), money_points=4.0, total=50.0)


def test_parse_startups_keeps_only_allowed_fields():
    rows = trustmrr.parse_startups(API_PAGE)
    assert rows[0] == {"name": "InvoiceNudge", "category": "fintech", "description": "Automatic invoice reminders for "
                       "freelancers", "website": "https://invoicenudge.example", "mrr": 12000.0, "revenue_30d": 12500.0}
    assert "some_founder" not in json.dumps(rows)


def test_trustmrr_client_uses_bearer_key_list_endpoint_and_rate_limits():
    seen, sleeps = [], []
    answers = [httpx.Response(429, headers={"X-RateLimit-Reset": str(time.time() + 20)}, json={}),
               httpx.Response(200, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(time.time() + 30)},
                              json=API_PAGE)]

    def handler(request):
        seen.append(request)
        return answers.pop(0)

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"Authorization": "Bearer tmrr_test"})
    src = trustmrr.TrustMRRSource(key="tmrr_test", client=client, sleep=sleeps.append)
    rows = src.page("fintech")
    assert rows[0]["name"] == "InvoiceNudge"
    req = seen[-1]
    assert req.url.path == "/api/v1/startups" and req.url.params["category"] == "fintech"
    assert req.url.params["limit"] == "10" and req.headers["Authorization"] == "Bearer tmrr_test"
    assert len(sleeps) == 3 and all(1 <= s <= trustmrr.MAX_WAIT for s in sleeps)  # 429 reset, 6.5 s gap, Remaining=0


def test_key_from_env_or_file(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("TRUSTMRR_API_KEY", raising=False)
    assert trustmrr.trustmrr_key() is None
    (tmp_path / "wouldpay").mkdir()
    (tmp_path / "wouldpay" / "keys.toml").write_text('trustmrr_api_key = "tmrr_file"\n')
    assert trustmrr.trustmrr_key() == "tmrr_file"
    monkeypatch.setenv("TRUSTMRR_API_KEY", "tmrr_env")
    assert trustmrr.trustmrr_key() == "tmrr_env"


def test_budgets():
    assert money.budget("Hourly: $15-$40 - Intermediate") == "$15–40/hour"
    assert money.budget("Fixed-price - Est. Budget: $1,500 - Posted 2 days ago") == "$1.5k fixed"
    assert money.budget("$25 to $50 per hour") == "$25–50/hour"
    assert money.budget("We raised $2M last year") is None


def test_collect_levels_and_order():
    i = idea()
    competitors = {"competitors": [{"name": "Chaser", "kind": "product", "prices": ["$29/mo"], "url": "https://c.example"},
                                   {"name": "G2", "kind": "review site", "prices": ["$10/mo"], "url": "https://g2.com"}],
                   "apps": [{"name": "Remindly", "price": 4.99, "price_text": "$4.99", "url": "https://apps.apple.com/a"},
                            {"name": "FreeOne", "price": 0, "price_text": "Free"}]}
    jobs = [post("web:1", "Build automatic invoice reminders in QuickBooks", "Fixed-price - Budget: $500",
                 "https://www.upwork.com/freelance-jobs/apply/x", "search"),
            post("web:2", "Logo design", "Budget: $50", "https://www.upwork.com/freelance-jobs/apply/y", "search")]
    ev = money.collect(i, trustmrr.parse_startups(API_PAGE), competitors, jobs)
    assert [e.level for e in ev] == ["verified", "listed", "listed", "paid"]
    assert ev[0].label == "$12k MRR · InvoiceNudge" and ev[1].label == "$29/mo · Chaser"
    assert ev[3].label.startswith("$500 fixed")


def test_money_rating_goes_up_verified_most_claimed_least():
    def rated(level):
        i = idea()
        apply_money_proof(i, [money.Evidence(level, "x")])
        return i.ratings.money, i.total

    v, l, p, c = (rated(x) for x in ("verified", "listed", "paid", "claimed"))
    assert v[0] >= l[0] >= p[0] >= c[0] and v[0] > c[0]
    assert v[1] > idea().total
    i = idea()
    apply_money_proof(i, [])
    assert i.ratings.money == 2 and i.total == 50.0


def test_compact_never_passes_on_trustmrr_data():
    i = idea()
    apply_money_proof(i, [money.Evidence("verified", "$12k MRR · InvoiceNudge", "https://x"),
                          money.Evidence("listed", "$29/mo · Chaser")])
    c = json.dumps(i.compact())
    assert "InvoiceNudge" not in c and '"verified_revenue_matches": 1' in c and "Chaser" in c


def test_refresh_fetches_trustmrr_weekly_and_analyze_uses_it(tmp_path):
    class FakeTM:
        ready = True

        def __init__(self):
            self.calls = 0

        def collect(self, cats, cancel=None):
            self.calls += 1
            assert "fintech" in cats and len(cats) <= 15
            return trustmrr.parse_startups(API_PAGE)

    class FakeHN:
        def search(self, q, days, tags="(story,comment)"):
            return [post("hn:1", "Is there a tool for automatic invoice reminders? I'd pay $20/month",
                         "Freelancer here, I chase invoices manually every week and I'd pay for invoice reminders.")]

    st, tm = Store(tmp_path / "m.db"), FakeTM()
    s = Settings(sources=["hn"], hn_phrases=["x"], hn_proof_phrases=[], hn_wish_phrases=[])
    res = pipeline.refresh(s, st, clients={"hn": FakeHN(), "trustmrr": tm})
    assert tm.calls == 1 and res.sources["trustmrr"].saved == 2
    pipeline.refresh(s, st, clients={"hn": FakeHN(), "trustmrr": tm})
    assert tm.calls == 1  # cached for a week
    stored = st.trustmrr_rows()
    assert {r["name"] for r in stored} == {"InvoiceNudge", "NoMoney"} and "xHandle" not in stored[0]
    ideas = pipeline.load_ideas(s, st)
    assert ideas[0].money_proof and ideas[0].money_proof[0].level == "verified"
    assert st.clear_trustmrr() == 2 and not st.trustmrr_rows()


def test_no_key_no_trustmrr(tmp_path, monkeypatch):
    monkeypatch.delenv("TRUSTMRR_API_KEY", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    st = Store(tmp_path / "m.db")
    res = pipeline.refresh(Settings(sources=[]), st)
    assert "trustmrr" not in res.sources and not res.errors
