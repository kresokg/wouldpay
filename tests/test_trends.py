"""Trends: weekly post counts, Growing / Steady / Fading, saved history and filters."""

import time

from wouldpay import pipeline
from wouldpay.brain import trend
from wouldpay.config import Settings
from wouldpay.models import Idea, Post
from wouldpay.store import Store

NOW = time.time()
DAY = 86400


def post(uid, age_days, tags=""):
    return Post(uid=uid, source="hn", community="Ask HN", title="Is there a tool for invoice reminders?",
                text="I'd pay for invoice reminder software for my small business.", score=10, num_comments=3,
                created_utc=NOW - age_days * DAY, url=f"https://example.com/{uid}", tags=tags)


def test_weekly_counts_oldest_first_and_skip_undated():
    posts = [post("a", 1), post("b", 2), post("c", 9), post("d", 50), post("e", 1, "date:unknown"), post("f", 80)]
    weeks = trend.weekly_counts(posts, NOW)
    assert len(weeks) == 8
    assert weeks[-1] == 2 and weeks[-2] == 1 and weeks[0] == 1  # 50 days ago is week 8; 80 days is outside
    assert sum(weeks) == 4


def test_labels():
    assert trend.label([0, 0, 1, 0, 0, 1, 3, 4]) == trend.GROWING
    assert trend.label([0, 0, 0, 0, 0, 0, 1, 2]) == trend.GROWING  # nothing before, 3 recent
    assert trend.label([0, 0, 0, 0, 0, 0, 1, 1]) == ""  # too few posts to call
    assert trend.label([0, 0, 3, 3, 3, 3, 0, 1]) == trend.FADING
    assert trend.label([0, 0, 2, 2, 2, 2, 2, 2]) == trend.STEADY
    assert trend.growth([0, 0, 0, 0, 0, 0, 4, 4]) > trend.growth([0, 0, 1, 1, 1, 1, 2, 2])


def test_sparkline_is_small_svg():
    svg = trend.sparkline_svg([0, 1, 2, 3, 2, 1, 0, 5])
    assert svg.startswith("<svg") and "polyline" in svg and "<script" not in svg
    assert trend.sparkline_svg([]) == ""


def test_history_counts_posts_that_left_the_window():
    # A day 40 days back saved by an earlier refresh: the post itself is no longer loaded.
    old_day = trend.day_key(NOW - 40 * DAY)
    weeks = trend.weekly_counts([post("a", 1)], NOW, {old_day: 3})
    assert sum(weeks) == 4 and weeks[-1] == 1


def test_snapshot_is_saved_and_never_goes_down(tmp_path):
    st = Store(tmp_path / "t.db")
    st.save_idea_days({"hn:1": {trend.day_key(NOW): 2}})
    st.save_idea_days({"hn:1": {trend.day_key(NOW): 1}})
    assert st.idea_days() == {"hn:1": {trend.day_key(NOW): 2}}
    st.save_idea_days({"hn:2": {"2001-01-01": 5}})  # far too old: dropped
    assert "hn:2" not in st.idea_days()


def test_apply_trends_uses_history_under_any_post_of_the_idea():
    idea = Idea(id="hn:new-lead", label="x", posts=[post("hn:new-lead", 1), post("hn:old-lead", 2)])
    history = {"hn:old-lead": {trend.day_key(NOW - 3 * DAY): 2}}  # saved when the other post led the idea
    pipeline.apply_trends([idea], history, NOW)
    assert sum(idea.weekly) == 4 and idea.trend == trend.GROWING  # 2 live posts + 2 saved on another day
    assert idea.compact()["trend"] == "Growing" and idea.compact()["weekly_posts"] == idea.weekly


def test_filter_and_sort_growing():
    a = Idea(id="a", label="a", posts=[post("a", 1)], total=90, weekly=[1, 1, 1, 1, 1, 1, 1, 1], trend="Steady")
    b = Idea(id="b", label="b", posts=[post("b", 1)], total=10, weekly=[0, 0, 0, 0, 0, 0, 3, 3], trend="Growing")
    c = Idea(id="c", label="c", posts=[post("c", 1)], total=50)
    assert [i.id for i in pipeline.filter_ideas([a, b, c], sort_by="growing")][0] == "b"
    assert [i.id for i in pipeline.filter_ideas([a, b, c], trend="growing")] == ["b"]
    assert [i.id for i in pipeline.filter_ideas([a, b, c], trend="Steady")] == ["a"]


def test_refresh_saves_a_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("WOULDPAY_HOME", str(tmp_path))

    class FakeHN:
        def search(self, q, days, tags="(story,comment)"):
            return [post("hn:1", 1), post("hn:2", 3)]

    st = Store(tmp_path / "ideas.db")
    s = Settings(sources=["hn"], hn_phrases=["x"], hn_proof_phrases=[], hn_wish_phrases=[])
    pipeline.refresh(s, st, hn=FakeHN())
    assert st.idea_days()  # at least one idea got its daily counts saved
