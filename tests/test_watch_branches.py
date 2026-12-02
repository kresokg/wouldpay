"""Watch words limited to business branches."""

import time

from wouldpay import pipeline
from wouldpay.cli import main
from wouldpay.config import Settings, dump, load
from wouldpay.models import Idea, Post


def post(uid, title, community="Ask HN", tags=""):
    return Post(uid=uid, source="hn", community=community, title=title, text="", score=1, num_comments=0,
                created_utc=time.time(), url="https://example.com", tags=tags)


def test_old_watch_lists_load_and_limits_are_saved(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('watch_words = ["no-show", "invoice"]\n')
    old = load(path)
    assert old.watch_words == ["no-show", "invoice"] and old.watch_branches == {}
    s = Settings(watch_words=["no-show", "invoice"], watch_branches={"no-show": ["clinics", "salons"], "gone": ["law"]})
    path.write_text(dump(s))
    assert load(path).watch_branches == {"no-show": ["clinics", "salons"]}  # words no longer watched are dropped


def test_limited_word_only_matches_posts_of_its_branches():
    s = Settings(watch_words=["no-show", "invoice"], watch_branches={"no-show": ["clinics", "salons"]})
    posts = [post("1", "Dental clinic no-show reminders?"), post("2", "Restaurant no-show deposits"),
             post("3", "Imported no-show note", tags="branch:salons"), post("4", "Invoice reminders for anyone")]
    m = pipeline.watch_matches(s, posts)
    assert [p.uid for p in m["no-show"]] == ["1", "3"] and [p.uid for p in m["invoice"]] == ["4"]


def test_idea_watch_hits_are_limited():
    s = Settings(watch_words=["no-show"], watch_branches={"no-show": ["clinics"]})
    a = Idea(id="a", label="a", posts=[post("a", "x")], branches=["clinics"], watch_hits=["no-show"])
    b = Idea(id="b", label="b", posts=[post("b", "x")], branches=["restaurants"], watch_hits=["no-show"])
    pipeline.limit_watch_hits(s, [a, b])
    assert a.watch_hits == ["no-show"] and b.watch_hits == []


def test_cli_add_with_branch(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("WOULDPAY_HOME", str(tmp_path / "data"))
    assert main(["watch", "add", "no-show", "--branch", "clinics,salons"]) == 0
    assert "only in clinics, salons" in capsys.readouterr().out
    assert load().watch_branches == {"no-show": ["clinics", "salons"]}
    assert main(["watch", "add", "x", "--branch", "nope"]) == 1
    assert main(["watch", "remove", "no-show"]) == 0 and load().watch_branches == {}
