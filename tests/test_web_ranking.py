"""Web search results: real dates from Brave when given, neutral recency and engagement when not."""

import time

from wouldpay.brain import score
from wouldpay.brain.score import _engagement, _recency, build_ideas
from wouldpay.config import Profile
from wouldpay.models import Post
from wouldpay.sources.websearch import UNKNOWN_DATE, parse_date, parse_results

DAY = 86400
NOW = 1_796_000_000.0


def test_parse_date_formats():
    assert parse_date("3 days ago", NOW) == NOW - 3 * DAY
    assert parse_date("an hour ago", NOW) == NOW - 3600
    assert parse_date("2 weeks ago", NOW) == NOW - 14 * DAY
    iso = parse_date("2026-11-29T10:00:00", NOW)
    assert iso is not None and abs(iso - parse_date("November 29, 2026", NOW) - 10 * 3600) < 1
    assert parse_date("2026-11-29T10:00:00Z", NOW) == iso
    for bad in (None, "", "yesterday-ish", "2999-01-01T00:00:00"):
        assert parse_date(bad, NOW) is None


def test_results_use_brave_dates_or_are_marked_unknown():
    payload = {"web": {"results": [
        {"url": "https://www.quora.com/Is-there-a-tool-for-x", "title": "Is there a tool for X?",
         "description": "Is there a tool that does X", "page_age": "2026-11-01T08:00:00", "age": "November 1, 2026"},
        {"url": "https://www.g2.com/products/acme/reviews", "title": "Acme reviews", "description": "I wish it had Y",
         "age": "5 days ago"},
        {"url": "https://www.capterra.com/p/1/acme/reviews/", "title": "Acme", "description": "I wish it had Z"},
    ]}}
    dated, relative, undated = parse_results(payload)
    assert dated.tags == "" and time.gmtime(dated.created_utc)[:3] == (2026, 11, 1)
    assert relative.tags == "" and abs(time.time() - 5 * DAY - relative.created_utc) < 60
    assert undated.tags == UNKNOWN_DATE and abs(time.time() - undated.created_utc) < 60


def _web(uid, text, tags=UNKNOWN_DATE, age_days=0.0, title="Is there a tool to sync Stripe invoices to QuickBooks?"):
    return Post(uid=uid, source="search", community="quora.com", title=title, text=text, score=0, num_comments=0,
                created_utc=time.time() - age_days * DAY, url=f"https://www.quora.com/{uid}", tags=tags)


def test_undated_web_posts_get_neutral_recency_and_engagement():
    now = time.time()
    undated = _web("w1", "x")
    assert _recency(undated, now) == score.UNKNOWN_DATE_RECENCY
    fresh = _web("w2", "x", tags="")
    assert _recency(fresh, now) > 0.99  # a real date of today still counts as new
    assert _engagement(undated) == score.NEUTRAL_ENGAGEMENT > 0
    hn = Post(uid="hn:1", source="hn", community="Ask HN", title="t", text="", score=0, num_comments=0,
              created_utc=now, url="u")
    assert _engagement(hn) == 0  # a real post with no votes is still zero


def test_undated_posts_never_make_an_idea_rising():
    text = "I copy Stripe invoices into QuickBooks by hand every week, takes 3 hours a week. I'd pay for this."
    undated = [_web(f"u{i}", text) for i in range(3)]
    ideas = build_ideas(undated, Profile())
    assert len(ideas) == 1 and len(ideas[0].posts) == 3
    assert not ideas[0].rising and ideas[0].recent_posts == 0

    dated = [_web(f"d{i}", text, tags="", age_days=1) for i in range(3)]
    ideas = build_ideas(dated, Profile())
    assert ideas[0].rising and ideas[0].recent_posts == 3
