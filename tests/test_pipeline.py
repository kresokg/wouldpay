import json

import pytest
from sample_data import HN_HITS, REDDIT_COMMENTS, REDDIT_LISTING

from wouldpay import pipeline, report
from wouldpay.config import Settings, dump, load
from wouldpay.sources.base import SourceError
from wouldpay.sources.hn import parse_hits
from wouldpay.sources.reddit import parse_comments, parse_listing
from wouldpay.store import Store


class FakeReddit:
    json_blocked = False

    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail

    def subreddit_top(self, sub, period="month"):
        self.calls += 1
        if self.fail:
            raise SourceError("HTTP 403", 403)
        return parse_listing(REDDIT_LISTING)

    def search(self, q, period="month", subreddit=None):
        self.calls += 1
        return []

    def comments(self, url):
        return parse_comments(REDDIT_COMMENTS)


class FakeHN:
    def search(self, q, days, tags="(story,comment)"):
        return parse_hits(HN_HITS)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("WOULDPAY_HOME", str(tmp_path))
    s = Settings(sources=["reddit", "hn"], subreddits={"x": ["marketing"]}, proof_subreddits=[], search_phrases=['"q"'], hn_phrases=["a"],
                 hn_proof_phrases=[], count_comments_for_top=2)
    return s, Store(tmp_path / "t.db")


def test_refresh_and_cache(env):
    settings, store = env
    fr = FakeReddit()
    res = pipeline.refresh(settings, store, reddit=fr, hn=FakeHN())
    assert res.posts > 0 and not res.errors
    assert store.get_post("reddit:a1").metoo == 3
    calls = fr.calls
    res2 = pipeline.refresh(settings, store, reddit=fr, hn=FakeHN())
    assert fr.calls == calls and res2.cached > 0  # second run uses the cache


def test_reddit_blocked_falls_back_to_hn(env):
    settings, store = env
    res = pipeline.refresh(settings, store, reddit=FakeReddit(fail=True), hn=FakeHN())
    assert any("Other sources are still used" in e for e in res.errors)
    assert store.get_post("hn:9001") is not None


def test_ideas_filters_and_reports(env):
    settings, store = env
    pipeline.refresh(settings, store, reddit=FakeReddit(), hn=FakeHN())
    ideas = pipeline.load_ideas(settings, store)
    assert ideas
    assert all("hn" in i.sources for i in pipeline.filter_ideas(ideas, source="hn"))
    assert all("finance" in i.categories or i.idea_type == "finance" for i in pipeline.filter_ideas(ideas, category="finance"))
    by_effort = pipeline.filter_ideas(ideas, sort_by="effort")
    assert by_effort[0].ratings.effort == max(i.ratings.effort for i in ideas)
    md = report.ideas_markdown(ideas)
    assert "Why it ranks" in md
    assert report.ideas_csv(ideas).startswith("score,idea")
    _, digest = pipeline.weekly_digest(settings, store)
    assert digest.startswith("# Weekly digest")


def test_notebook(env):
    settings, store = env
    store.star("reddit:a1", "Reports", "https://x", {"a": 1})
    store.update_note("reddit:a1", note="call 3 agencies", status="validating")
    row = store.notebook()[0]
    assert row["note"] == "call 3 agencies" and row["status"] == "validating" and row["snapshot"] == {"a": 1}
    with pytest.raises(ValueError):
        store.update_note("reddit:a1", status="bogus")


def test_config_roundtrip(tmp_path):
    s = Settings()
    s.days = 14
    s.profile.skills = ["go", 'quote"d']
    s.ai_commands = {"claude": ["claude", "-p", "--tools", ""]}
    path = tmp_path / "c.toml"
    path.write_text(dump(s))
    loaded = load(path)
    assert loaded.days == 14 and loaded.profile.skills == ["go", 'quote"d']
    assert loaded.subreddits == s.subreddits
    assert loaded.ai_commands == {"claude": ["claude", "-p", "--tools", ""]}


def test_reddit_block_skips_rest_and_is_remembered(env):
    settings, store = env
    settings.subreddits = {"x": ["a", "b", "c"]}
    fr = FakeReddit(fail=True)
    res = pipeline.refresh(settings, store, reddit=fr, hn=FakeHN())
    assert fr.calls == 1  # stopped after the first refusal
    assert store.get_post("hn:9001") is not None
    fr2 = FakeReddit(fail=True)
    res2 = pipeline.refresh(settings, store, reddit=fr2, hn=FakeHN())
    assert fr2.calls == 0 and any("skipped" in e for e in res2.errors)


def test_hacker_news_jobs_run_first(env):
    settings, _ = env
    jobs = pipeline.plan_jobs(settings, FakeReddit(), FakeHN())
    assert jobs[0].key.startswith("hn:") and jobs[-1].key.startswith("reddit:")


def _post(uid, title, score):
    from wouldpay.models import Post
    return Post(uid=uid, source="reddit", community="smallbusiness", title=title,
                text="I'd pay $30/month for a tool that sends invoice reminders to clients automatically. "
                     "Our agency loses hours every week chasing unpaid invoices in a spreadsheet.",
                score=score, num_comments=10, created_utc=__import__("time").time() - 3600,
                url=f"https://example.com/{uid}", kind="post")


def test_stars_and_ai_answers_follow_the_idea_when_its_lead_post_changes(env):
    settings, store = env
    store.upsert_posts([_post("reddit:old", "Invoice reminder tool for agency clients", 50)])
    idea = pipeline.load_ideas(settings, store)[0]
    assert idea.id == "reddit:old"
    store.star(idea.id, idea.label)
    store.update_note(idea.id, note="my note")
    store.save_analysis(idea.id, "card", "claude", json.dumps({"ratings": {"money": 5}}))

    # A better post about the same thing arrives and becomes the lead.
    store.upsert_posts([_post("reddit:new", "Invoice reminder tool for agency clients please", 900)])
    idea = pipeline.load_ideas(settings, store)[0]
    assert idea.id == "reddit:new" and len(idea.posts) == 2
    assert store.starred_ids() == {"reddit:new"}
    assert store.notebook()[0]["note"] == "my note"
    assert store.get_analysis("reddit:new", "card") is not None
    assert idea.ai_ratings.get("money") == 5


def test_change_stamp_sees_hides_and_ai_answers_from_other_processes(env):
    settings, store = env
    store.upsert_posts([_post("reddit:a", "Invoice reminder tool for agency clients", 50)])
    s0 = store.change_stamp()
    other = Store(store.path)  # e.g. the MCP server or the command line
    other.hide(["reddit:a"], "reddit:a", "x")
    s1 = store.change_stamp()
    assert s1 != s0
    other.save_analysis("reddit:a", "check", "claude", "{}")
    assert store.change_stamp() != s1
