"""Check competitors: searches built from the idea, price hints, App Store apps, saving, no-key fallback."""

import json
import time

from wouldpay import mcp_server, validate
from wouldpay.ai import runner
from wouldpay.config import Settings
from wouldpay.models import Idea, Post
from wouldpay.sources.base import SourceError
from wouldpay.store import Store

BRAVE = {"web": {"results": [
    {"title": "InvoiceNudge - Automatic invoice reminders for freelancers", "url": "https://www.invoicenudge.example/pricing",
     "description": "Plans from $9 per user. Pro is $29/mo. Free plan available.", "extra_snippets": ["Raised $5M"]},
    {"title": "10 Best Invoice Reminder Software of 2026 | G2", "url": "https://www.g2.com/categories/invoice",
     "description": "Compare the best tools."},
    {"title": "Is there an app for invoice reminders? : r/freelance", "url": "https://www.reddit.com/r/freelance/comments/abc/x/",
     "description": "I'd pay $10/month"},
    {"title": "Jane Doe | LinkedIn", "url": "https://www.linkedin.com/in/someone", "description": "Founder"},
]}}
ITUNES = [
    {"trackName": "Chaser Invoices", "trackViewUrl": "https://apps.apple.com/us/app/chaser/id1?uo=4", "price": 4.99,
     "formattedPrice": "$4.99", "currency": "USD", "userRatingCount": 1200, "averageUserRating": 4.56,
     "primaryGenreName": "Business", "sellerName": "A Person Who Should Not Be Stored", "artistName": "Same Person"},
    {"trackName": "Tiny Reminders", "price": 0, "formattedPrice": "Free", "userRatingCount": 30},
]


class FakeWeb:
    ready = True

    def __init__(self, fail=False):
        self.queries, self.fail = [], fail

    def raw(self, q, count=10):
        self.queries.append(q)
        if self.fail:
            raise SourceError("HTTP 429", 429)
        return BRAVE


class NoKey(FakeWeb):
    ready = False


class FakeApps:
    def __init__(self):
        self.terms = []

    def search_apps(self, term, limit=10):
        self.terms.append(term)
        return ITUNES


def idea():
    p = Post(uid="hn:1", source="hn", community="Ask HN", title="Is there a tool for automatic invoice reminders?",
             text="I'd pay for it", score=5, num_comments=2, created_utc=time.time(), url="https://example.com/1")
    return Idea(id="hn:1", label=p.title, posts=[p])


def test_terms_and_price_hints():
    assert validate.idea_terms(idea()) == "invoice reminders"
    hints = validate.price_hints("Plans from $9 per user. Pro is $29/mo. We raised $5M. Free plan available.")
    assert hints == ["from $9 per user", "$29/mo", "free plan"]


def test_check_runs_three_searches_parses_and_saves(tmp_path):
    st, web, apps = Store(tmp_path / "v.db"), FakeWeb(), FakeApps()
    res = validate.check_competitors(idea(), Settings(), st, web=web, apps=apps)
    assert web.queries == ["invoice reminders software", "invoice reminders pricing", "invoice reminders alternatives"]
    names = [c["name"] for c in res["competitors"]]
    assert names[0] == "InvoiceNudge" and "G2" in names
    assert not any("reddit" in c["domain"] or "linkedin" in c["domain"] for c in res["competitors"])
    assert res["competitors"][0]["prices"][:2] == ["from $9 per user", "$29/mo"]
    app = res["apps"][0]
    assert app["name"] == "Chaser Invoices" and app["price"] == 4.99 and app["ratings"] == 1200
    assert app["url"] == "https://apps.apple.com/us/app/chaser/id1"
    assert "Person" not in json.dumps(res)  # developer names are never stored
    # Saved: opening again makes no requests.
    again = validate.check_competitors(idea(), Settings(), st, web=FakeWeb(fail=True), apps=FakeApps())
    assert again == res and st.get_analysis("hn:1", validate.KIND)["provider"] == "brave+itunes"
    # Refresh searches again; a failing search becomes a note, not a crash.
    fresh = validate.check_competitors(idea(), Settings(), st, refresh=True, web=FakeWeb(fail=True), apps=FakeApps())
    assert fresh["competitors"] == [] and any("429" in n for n in fresh["notes"])
    assert "Chaser Invoices" in validate.table_text(fresh)


def test_without_brave_key_only_app_store(tmp_path):
    st, web = Store(tmp_path / "v.db"), NoKey()
    res = validate.check_competitors(idea(), Settings(), st, web=web, apps=FakeApps())
    assert web.queries == [] and res["apps"] and any("No Brave key" in n for n in res["notes"])


def test_ai_summary_is_saved_and_snippets_are_marked_untrusted(tmp_path, monkeypatch):
    st = Store(tmp_path / "v.db")
    validate.check_competitors(idea(), Settings(), st, web=FakeWeb(), apps=FakeApps())
    prompts = []
    monkeypatch.setattr(runner, "run", lambda p, prompt, t, o: prompts.append(prompt) or "## Verdict: niche down")
    assert validate.summarise(idea(), Settings(), st, "claude") == "## Verdict: niche down"
    assert "UNTRUSTED" in prompts[0] and "InvoiceNudge" in prompts[0]
    assert validate.summarise(idea(), Settings(), st, "claude") == "## Verdict: niche down" and len(prompts) == 1


def test_mcp_tool(monkeypatch, tmp_path):
    st = Store(tmp_path / "v.db")
    monkeypatch.setattr(mcp_server, "_ctx", lambda: (Settings(), st))
    monkeypatch.setattr(mcp_server.pipeline, "load_ideas", lambda s, store, days=None: [idea()])
    monkeypatch.setattr(validate, "check_competitors",
                        lambda i, s, store, refresh=False, terms=None: {"terms": "x", "competitors": [], "apps": []})
    assert mcp_server.check_competitors("hn:1")["idea_id"] == "hn:1"
    assert "error" in mcp_server.check_competitors("nope")
    assert mcp_server.check_competitors in mcp_server.WRITE_TOOLS


GAP_PAYLOAD = {"web": {"results": [
    {"title": "InvoiceNudge alternatives", "url": "https://alternativeto.net/x",
     "description": "InvoiceNudge doesn't support SMS reminders. Great UI though. It is too expensive for freelancers!"},
    {"title": "Someone | LinkedIn", "url": "https://www.linkedin.com/in/x", "description": "I hate that it can't do SMS"},
]}}


class GapWeb(FakeWeb):
    def raw(self, q, count=10):
        self.queries.append(q)
        return GAP_PAYLOAD


def test_gap_finder(tmp_path):
    st = Store(tmp_path / "g.db")
    assert "Run Check competitors first" in validate.find_gaps(idea(), Settings(), st, web=GapWeb())["notes"][0]
    validate.check_competitors(idea(), Settings(), st, web=FakeWeb(), apps=FakeApps())
    web = GapWeb()
    g = validate.find_gaps(idea(), Settings(), st, web=web)
    assert web.queries[:2] == ['"InvoiceNudge" alternative', '"InvoiceNudge" missing OR "wish it had" OR "doesn\'t support"']
    assert len(web.queries) == 2 * len(g["competitors"]) and g["searches"] == len(web.queries)
    first = g["competitors"][0]
    assert first["complaints"] == ["InvoiceNudge doesn't support SMS reminders.",
                                   "It is too expensive for freelancers!"]  # LinkedIn snippet never used
    again = GapWeb()
    assert validate.find_gaps(idea(), Settings(), st, web=again) == g and again.queries == []  # saved
    assert "No Brave key" in validate.find_gaps(idea(), Settings(), st, refresh=True, web=NoKey())["notes"][0]
