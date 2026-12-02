"""Ready-made web searches (Quora, Indie Hackers, Product Hunt, reviews, Upwork…) and Ask HN wish threads."""

from wouldpay import pipeline
from wouldpay.config import HN_WISH_PHRASES, WEB_PRESETS, Settings, dump, load
from wouldpay.sources.websearch import parse_results

import pytest as _pytest

from wouldpay import config as _config


@_pytest.fixture(autouse=True)
def _general_searches_only(monkeypatch):
    """These tests check the general searches on their own: the general branch's extra AI searches are emptied."""
    monkeypatch.setitem(_config.BRANCH_PACKS, _config.GENERAL_BRANCH,
                        {"label": "general", "subreddits": [], "web": [], "se_phrases": [], "hn_phrases": [],
                         "appstore_terms": [], "feeds": [], "keywords": []})



class FakeSearch:
    ready = True

    def __init__(self):
        self.queries = []

    def search(self, q, days):
        self.queries.append(q)
        return []


class FakeHN:
    def __init__(self):
        self.calls = []

    def search(self, q, days, tags="(story,comment)"):
        self.calls.append((q, tags))
        return []


def test_every_site_has_a_ready_made_search():
    queries = " ".join(q for _g, _l, q in WEB_PRESETS.values())
    for site in ("reddit.com", "quora.com", "indiehackers.com", "producthunt.com", "community.hubspot.com",
                 "g2.com", "capterra.com", "trustpilot.com", "chromewebstore.google.com", "upwork.com"):
        assert f"site:{site}" in queries, site
    assert len(WEB_PRESETS) <= 25  # keep a daily refresh within Brave's free monthly credit


def test_switched_on_presets_and_own_searches_run_once_each():
    s = Settings(web_presets=["quora-tool", "g2-wish"],
                 web_queries=['site:example.com "is there a tool"', WEB_PRESETS["g2-wish"][2]])
    assert s.web_query_list == [WEB_PRESETS["quora-tool"][2], WEB_PRESETS["g2-wish"][2],
                                'site:example.com "is there a tool"']
    ws = FakeSearch()
    jobs = pipeline.plan_jobs(s, clients={"search": ws})
    for j in jobs:
        j.run(30)
    assert ws.queries == s.web_query_list
    assert Settings(web_presets=[]).web_query_list == []


def test_presets_are_saved_and_old_reddit_searches_are_not_doubled(tmp_path):
    path = tmp_path / "config.toml"
    s = Settings(web_presets=["ih-tool", "upwork-automate"], web_queries=["mine"])
    path.write_text(dump(s))
    loaded = load(path)
    assert loaded.web_presets == ["ih-tool", "upwork-automate"] and loaded.web_queries == ["mine"]

    # A settings file from before: the Reddit searches lived in web_queries, and there was no web_presets line.
    path.write_text('web_queries = ["site:reddit.com \\"is there a tool\\"", "mine"]\n')
    old = load(path)
    assert old.web_queries == ["mine"] and old.web_presets == list(WEB_PRESETS)
    assert old.web_query_list.count('site:reddit.com "is there a tool"') == 1


def test_ask_hn_wish_threads_are_searched():
    hn = FakeHN()
    jobs = pipeline.plan_jobs(Settings(hn_phrases=[], hn_proof_phrases=[]), clients={"hn": hn})
    for j in jobs:
        j.run(30)
    assert [q for q, _t in hn.calls if q] == HN_WISH_PHRASES
    assert all(t == "(ask_hn,comment)" for q, t in hn.calls if q)


def test_review_and_job_results_keep_their_site_as_community():
    payload = {"web": {"results": [
        {"url": "https://www.g2.com/products/acme-crm/reviews", "title": "Acme CRM Reviews",
         "description": "I wish it had a proper Gmail sync"},
        {"url": "https://www.upwork.com/freelance-jobs/apply/Automate-invoices_~01ab/", "title": "Automate invoices",
         "description": "Looking for someone to automate our invoice emails"},
    ]}}
    g2, job = parse_results(payload)
    assert g2.community == "g2.com" and g2.uid.startswith("web:") and "Gmail sync" in g2.text
    assert job.community == "upwork.com" and job.source == "search"
