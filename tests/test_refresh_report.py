"""Refresh lock, per-source reports, since-last-refresh pulls, cancel and clean-up."""

import argparse
import subprocess
import sys
import time

import pytest
from sample_data import HN_HITS

from wouldpay import cli, mcp_server, pipeline
from wouldpay.config import Settings
from wouldpay.models import Post
from wouldpay.sources.base import SourceError
from wouldpay.sources.hn import parse_hits
from wouldpay.store import KEEP_RUNS, LOCK_STALE_SECONDS, Store

import pytest as _pytest

from wouldpay import config as _config


@_pytest.fixture(autouse=True)
def _general_searches_only(monkeypatch):
    """These tests check the general searches on their own: the general branch's extra AI searches are emptied."""
    monkeypatch.setitem(_config.BRANCH_PACKS, _config.GENERAL_BRANCH,
                        {"label": "general", "subreddits": [], "web": [], "se_phrases": [], "hn_phrases": [],
                         "appstore_terms": [], "feeds": [], "keywords": []})


DAY = 86400


class FakeHN:
    """Records how many days back each request asked for."""

    def __init__(self, fail=False, interrupt_after=None):
        self.days: list[int] = []
        self.fail = fail
        self.interrupt_after = interrupt_after

    def search(self, q, days, tags="(story,comment)"):
        if self.interrupt_after is not None and len(self.days) >= self.interrupt_after:
            raise KeyboardInterrupt
        self.days.append(days)
        if self.fail:
            raise SourceError("HTTP 500", 500)
        return parse_hits(HN_HITS)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("WOULDPAY_HOME", str(tmp_path))
    s = Settings(sources=["hn"], hn_phrases=["a", "b"], hn_proof_phrases=[], hn_wish_phrases=[], days=30, count_comments_for_top=0)
    return s, Store(tmp_path / "ideas.db")


def _set_fetched(store, key, ago_days):
    with store.db:
        store.db.execute("UPDATE fetch_log SET fetched_at=? WHERE url=?", (time.time() - ago_days * DAY, key))


def _post(uid, source="hn", age_days=1.0):
    return Post(uid=uid, source=source, community="c", title=f"title {uid}", text="text", score=1, num_comments=0,
                created_utc=time.time() - age_days * DAY, url=f"https://example.com/{uid}", kind="post")


def _dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


# ---- lock ------------------------------------------------------------

def test_refresh_is_refused_while_another_one_runs(env):
    settings, store = env
    token = store.acquire_refresh_lock("timer")
    assert token and store.refresh_running()["trigger"] == "timer"
    hn = FakeHN()
    with pytest.raises(pipeline.RefreshBusy, match="daily timer"):
        pipeline.refresh(settings, store, hn=hn, trigger="web")
    assert hn.days == [] and store.recent_runs() == []  # nothing downloaded, no report
    store.release_refresh_lock(token)
    assert store.refresh_running() is None
    pipeline.refresh(settings, store, hn=hn)
    assert hn.days


def test_lock_from_another_program_is_seen(env):
    settings, store = env
    other = Store(store.path)  # e.g. the daily timer in its own process
    token = other.acquire_refresh_lock("cli")
    other.beat_refresh_lock(token, "3/10 · Hacker News · 3 of 10")
    running = store.refresh_running()
    assert running["trigger"] == "cli" and running["progress"].startswith("3/10")
    assert store.acquire_refresh_lock("web") is None


def test_stale_or_dead_lock_is_taken_over(env):
    settings, store = env
    store.acquire_refresh_lock("timer")
    with store.db:
        store.db.execute("UPDATE refresh_lock SET beat=?", (time.time() - LOCK_STALE_SECONDS - 5,))
    assert store.refresh_running() is None
    pipeline.refresh(settings, store, hn=FakeHN())  # no RefreshBusy

    store.acquire_refresh_lock("timer")
    with store.db:
        store.db.execute("UPDATE refresh_lock SET pid=?", (_dead_pid(),))
    assert store.refresh_running() is None
    pipeline.refresh(settings, store, hn=FakeHN(), force=True)


def test_lock_is_released_and_report_saved_when_refresh_crashes(env):
    settings, store = env

    class Broken:
        def search(self, *a, **k):
            raise RuntimeError("bug")

    with pytest.raises(RuntimeError):
        pipeline.refresh(settings, store, hn=Broken())
    assert store.refresh_running() is None
    assert store.recent_runs()[0]["status"] == "failed"


# ---- reports -----------------------------------------------------------

def test_per_source_report_is_saved(env):
    settings, store = env
    res = pipeline.refresh(settings, store, hn=FakeHN(), trigger="web")
    rep = res.sources["hn"]
    assert rep.label == "Hacker News" and rep.requests == 3 and rep.cached == 0  # 2 phrases + Ask HN
    assert rep.new == res.new > 0 and rep.saved >= rep.new
    run = store.recent_runs()[0]
    assert run["trigger"] == "web" and run["status"] == "ok"
    assert run["data"]["sources"]["hn"]["new"] == rep.new and run["data"]["mode"] == "full"

    res2 = pipeline.refresh(settings, store, hn=FakeHN(), force=True)
    assert res2.new == 0 and res2.sources["hn"].saved > 0  # same posts again: saved, not new


def test_cached_jobs_are_counted_but_not_in_progress(env):
    settings, store = env
    pipeline.refresh(settings, store, hn=FakeHN())
    _set_fetched(store, "hn:b", 1)  # only this one is due again
    labels = []
    res = pipeline.refresh(settings, store, lambda i, n, label: labels.append((i, n, label)), hn=FakeHN())
    assert res.cached == 2 and res.sources["hn"].cached == 2 and res.requests == 1
    assert labels[0] == (0, 1, "Hacker News · 1 of 1 · Hacker News 'b'")
    assert labels[-1] == (1, 1, "Done")


def test_errors_give_warnings_status(env):
    settings, store = env
    res = pipeline.refresh(settings, store, hn=FakeHN(fail=True))
    assert res.sources["hn"].errors and res.sources["hn"].skipped == 0
    assert store.recent_runs()[0]["status"] == "warnings"


def test_only_the_last_runs_are_kept(env):
    settings, store = env
    for _ in range(KEEP_RUNS + 3):
        pipeline.refresh(settings, store, hn=FakeHN())
    runs = store.recent_runs(50)
    assert len(runs) == KEEP_RUNS
    assert runs[0]["started"] >= runs[-1]["started"]


# ---- since last refresh, weekly full run, days= --------------------------

def test_since_last_refresh_and_weekly_full_run(env):
    settings, store = env
    hn = FakeHN()
    res = pipeline.refresh(settings, store, hn=hn)
    assert res.mode == "full" and hn.days == [30, 30, 30]  # first run: the whole window

    for key in ("hn:a", "hn:b", "hn:ask_hn"):
        _set_fetched(store, key, 3)  # last good download 3 days ago (older than the cache)
    hn.days.clear()
    res = pipeline.refresh(settings, store, hn=hn)
    assert res.mode == "since last refresh"
    assert hn.days == [3 + 1 + pipeline.OVERLAP_DAYS] * 3

    for key in ("hn:a", "hn:b", "hn:ask_hn"):
        _set_fetched(store, key, 3)
    _set_fetched(store, pipeline.FULL_KEY, pipeline.FULL_EVERY_DAYS + 1)
    hn.days.clear()
    res = pipeline.refresh(settings, store, hn=hn)
    assert res.mode == "full" and hn.days == [30, 30, 30]  # a week since the last full run

    for key in ("hn:a", "hn:b", "hn:ask_hn"):
        _set_fetched(store, key, 3)
    hn.days.clear()
    assert pipeline.refresh(settings, store, hn=hn, full=True).mode == "full" and hn.days == [30, 30, 30]


def test_job_days_is_capped_at_the_window(env):
    settings, store = env
    job = pipeline.Job("x", "hn:x", lambda d: [], "hn", 30)
    now = time.time()
    assert pipeline.job_days(job, store, True, now) == 30  # never downloaded
    store.log_fetch("hn:x", True)
    _set_fetched(store, "hn:x", 100)
    assert pipeline.job_days(job, store, True, now) == 30
    _set_fetched(store, "hn:x", 0.2)
    assert pipeline.job_days(job, store, True, now) == 1 + pipeline.OVERLAP_DAYS
    assert pipeline.job_days(job, store, False, now) == 30
    assert pipeline.job_days(pipeline.Job("f", "feed:x", lambda d: [], "feeds"), store, True, now) == 0


def test_days_override_ignores_cache_and_keeps_full_date(env):
    settings, store = env
    pipeline.refresh(settings, store, hn=FakeHN())
    full_at = store.fetched_at(pipeline.FULL_KEY)
    hn = FakeHN()
    res = pipeline.refresh(settings, store, hn=hn, days=7)  # everything is still in the cache
    assert res.mode == "last 7 days" and hn.days == [7, 7, 7] and res.cached == 0
    assert store.fetched_at(pipeline.FULL_KEY) == full_at  # a 7-day run is not a full one


def test_reddit_period():
    assert [pipeline.reddit_period(d) for d in (1, 2, 7, 8, 31, 32, 366, 400)] == [
        "day", "week", "week", "month", "month", "year", "year", "all"]


# ---- cancel ------------------------------------------------------------

def test_cancel_keeps_what_was_saved(env):
    settings, store = env
    hn = FakeHN()
    res = pipeline.refresh(settings, store, hn=hn, cancel=lambda: len(hn.days) >= 1)
    assert res.cancelled and len(hn.days) == 1 and res.sources["hn"].requests == 1
    assert store.count_posts() > 0
    run = store.recent_runs()[0]
    assert run["status"] == "cancelled" and run["data"]["cancelled"] is True
    assert store.fetched_at(pipeline.FULL_KEY) is None  # a cancelled run does not count as the weekly full one
    assert store.refresh_running() is None


def test_ctrl_c_keeps_a_partial_report(env):
    settings, store = env
    res = pipeline.refresh(settings, store, hn=FakeHN(interrupt_after=2))
    assert res.cancelled and res.sources["hn"].requests == 2
    assert store.recent_runs()[0]["status"] == "cancelled" and store.refresh_running() is None


def test_time_left():
    now = time.time()
    assert pipeline.time_left(now, 1, 10) == ""  # too early to tell
    assert pipeline.time_left(now - 30, 10, 20) == "under a minute left"
    assert pipeline.time_left(now - 300, 5, 20) == "about 15 min left"
    assert pipeline.time_left(now - 300, 20, 20) == ""


# ---- clean-up ------------------------------------------------------------

def _fill(store):
    store.upsert_posts([_post("hn:old"), _post("hn:old-starred"), _post("hn:old-ai"), _post("hn:new", age_days=2),
                        _post("feed:x", "feed", 400), _post("import:i", "import", 900)])
    with store.db:
        store.db.execute("UPDATE posts SET created_utc=? WHERE uid LIKE 'hn:old%'", (time.time() - 400 * DAY,))
    store.star("hn:old-starred", "starred")
    store.save_analysis("hn:old-ai", "card", "claude", "{}")


def test_delete_older_than_keeps_starred_ai_and_imported(env):
    _, store = env
    _fill(store)
    assert store.delete_older_than(365) == 2  # hn:old and feed:x
    left = {p.uid for p in store.posts_since(10000)}
    assert left == {"hn:old-starred", "hn:old-ai", "hn:new", "import:i"}


def test_delete_source_and_downloaded(env):
    _, store = env
    _fill(store)
    store.log_fetch("hn:a", True)
    store.log_fetch("feed:https://x", True)
    assert store.delete_source("hn") == 2  # hn:old, hn:new
    assert store.fetched_at("hn:a") is None and store.fetched_at("feed:https://x") is not None
    assert store.delete_downloaded() == 1  # feed:x
    assert {p.uid for p in store.posts_since(10000)} == {"hn:old-starred", "hn:old-ai", "import:i"}
    assert store.fetched_at("feed:https://x") is None
    assert store.compact() >= 0


# ---- command line --------------------------------------------------------

def _args(**kw):
    base = dict(force=False, sources=None, notify_watch=False, days=None, full=False)
    return argparse.Namespace(**{**base, **kw})


def test_cli_refresh_prints_the_table(env, capsys, monkeypatch):
    settings, store = env
    real = pipeline.refresh
    monkeypatch.setattr(pipeline, "refresh", lambda *a, **k: real(*a, hn=FakeHN(), **k))
    assert cli.cmd_refresh(_args(days=7), settings, store) == 0
    out = capsys.readouterr().out
    assert "Mode: last 7 days" in out and "Hacker News" in out and "Requests" in out and "Total" in out
    assert store.recent_runs()[0]["trigger"] == "cli"
    assert cli.cmd_refresh(_args(notify_watch=True), settings, store) == 0
    assert store.recent_runs()[0]["trigger"] == "timer"
    assert cli.cmd_refresh(_args(days=0), settings, store) == 1


def test_cli_refresh_when_busy(env, capsys):
    settings, store = env
    store.acquire_refresh_lock("web")
    assert cli.cmd_refresh(_args(), settings, store) == 1
    assert "already running" in capsys.readouterr().out


def test_cli_refresh_log(env, capsys):
    settings, store = env
    rl = argparse.Namespace(top=10, details=False, last=False)
    cli.cmd_refresh_log(rl, settings, store)
    assert "No refreshes" in capsys.readouterr().out
    pipeline.refresh(settings, store, hn=FakeHN(fail=True))
    pipeline.refresh(settings, store, hn=FakeHN(), force=True)
    cli.cmd_refresh_log(rl, settings, store)
    out = capsys.readouterr().out
    assert out.count("command line") == 2 and "warnings" in out and "Source" not in out
    cli.cmd_refresh_log(argparse.Namespace(top=10, details=False, last=True), settings, store)
    out = capsys.readouterr().out
    assert out.count("command line") == 1 and "Hacker News" in out and "Total" in out


def test_cli_clean_asks_before_deleting(env, capsys):
    settings, store = env
    _fill(store)
    n = store.count_posts()
    clean = lambda **kw: cli.cmd_clean(argparse.Namespace(**{**dict(old=False, source=None, all_downloaded=False,
                                                                     yes=False), **kw}), settings, store)
    assert clean() == 1  # nothing picked
    assert clean(old=True) == 0 and store.count_posts() == n  # only says what would go
    assert "--yes" in capsys.readouterr().out
    assert clean(old=True, yes=True) == 0 and store.count_posts() == n - 2
    assert clean(all_downloaded=True, yes=True) == 0
    assert {p.uid for p in store.posts_since(10000)} == {"hn:old-starred", "hn:old-ai", "import:i"}
    token = store.acquire_refresh_lock("web")
    assert clean(old=True, yes=True) == 1  # not while a refresh runs
    store.release_refresh_lock(token)


def test_cli_parser_knows_the_new_options():
    p = cli.build_parser()
    assert p.parse_args(["refresh", "--days", "7"]).days == 7
    assert p.parse_args(["refresh", "--full"]).full
    with pytest.raises(SystemExit):
        p.parse_args(["refresh", "--days", "7", "--full"])
    assert p.parse_args(["refresh-log", "--last"]).last
    assert p.parse_args(["clean", "--source", "feed", "--yes"]).source == "feed"


# ---- AI tool ---------------------------------------------------------------

def test_mcp_refresh_data_reports_and_handles_busy(env, monkeypatch):
    settings, store = env
    monkeypatch.setattr(mcp_server, "_ctx", lambda: (settings, store))
    real = pipeline.refresh
    monkeypatch.setattr(pipeline, "refresh", lambda *a, **k: real(*a, hn=FakeHN(), **k))
    res = mcp_server.refresh_data(days=500)
    assert res["mode"] == "last 365 days" and res["report"]["hn"]["requests"] == 3 and res["new_posts"] > 0
    assert store.recent_runs()[0]["trigger"] == "ai"
    store.acquire_refresh_lock("web")
    busy = mcp_server.refresh_data()
    assert busy["busy"] is True and "web app" in busy["message"] and "token" not in busy["running"]
