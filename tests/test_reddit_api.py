"""Reddit closed its RSS feeds and new API access in late 2026: direct Reddit is off by default and the
refresh points to Web search (Brave), which finds Reddit posts without contacting Reddit."""

from wouldpay import pipeline
from wouldpay.config import DEFAULT_SOURCES, Settings
from wouldpay.sources.base import SourceError
from wouldpay.sources.websearch import parse_results
from wouldpay.store import Store


def test_direct_reddit_is_off_by_default_and_web_search_has_reddit_queries():
    assert "reddit" not in DEFAULT_SOURCES and "reddit" not in Settings().sources
    queries = [q for q in Settings().web_query_list if q.startswith("site:reddit.com")]
    assert len(queries) >= 5
    assert any("MRR" in q for q in queries)  # revenue stories too


def test_reddit_refusal_points_to_web_search(tmp_path, monkeypatch):
    monkeypatch.setenv("WOULDPAY_HOME", str(tmp_path))

    class Refused:
        json_blocked = False

        def subreddit_top(self, *a):
            raise SourceError("HTTP 404", 404)

        search = subreddit_top

    s = Settings(sources=["reddit"], subreddits={"x": ["a", "b"]}, proof_subreddits=[], search_phrases=[],
                 count_comments_for_top=0)
    store = Store(tmp_path / "ideas.db")
    res = pipeline.refresh(s, store, reddit=Refused())
    assert any("Web search" in e and "Brave" in e for e in res.sources["reddit"].errors)
    res2 = pipeline.refresh(s, store, reddit=Refused())  # skipped for 3 hours, with the same advice
    assert any("retried after 3 hours" in e and "Web search" in e for e in res2.errors)


def test_web_search_reddit_results_keep_the_reddit_id():
    payload = {"web": {"results": [{"url": "https://www.reddit.com/r/SaaS/comments/abc123/is_there_a_tool/",
                                    "title": "Is there a tool for X? : r/SaaS", "description": "I'd pay for it"}]}}
    post = parse_results(payload)[0]
    assert post.uid == "reddit:abc123" and post.community == "r/SaaS" and post.source == "search"
    assert post.title == "Is there a tool for X?"
