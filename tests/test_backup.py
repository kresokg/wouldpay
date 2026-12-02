"""Daily database backups: copy, skip when done today, pruning, and a refresh that survives a failed backup."""

import argparse
import datetime as dt
import sqlite3
import time

from sample_data import HN_HITS

from wouldpay import backup, cli, pipeline
from wouldpay.config import Settings
from wouldpay.models import Post
from wouldpay.sources.hn import parse_hits
from wouldpay.store import Store


def _store(tmp_path, n=3):
    store = Store(tmp_path / "ideas.db")
    store.upsert_posts([Post(uid=f"hn:{i}", source="hn", community="c", title=f"title {i}", text="t", score=1,
                             num_comments=0, created_utc=time.time(), url=f"https://example.com/{i}")
                        for i in range(n)])
    return store


def test_backup_is_a_readable_copy_and_runs_once_a_day(tmp_path):
    store = _store(tmp_path)
    day = dt.date(2026, 12, 2)
    path = backup.backup_now(store, today=day)
    assert path == tmp_path / "backups" / "ideas-2026-12-02.db"
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM posts").fetchone()[0] == 3
    assert not list((tmp_path / "backups").glob("*.tmp"))

    store.upsert_posts([Post(uid="hn:new", source="hn", community="c", title="x", text="", score=0,
                             num_comments=0, created_utc=time.time(), url="u")])
    mtime = path.stat().st_mtime_ns
    assert backup.backup_now(store, today=day) == path
    assert path.stat().st_mtime_ns == mtime  # same day: skipped
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM posts").fetchone()[0] == 3


def test_pruning_keeps_daily_and_weekly_files(tmp_path):
    folder = tmp_path / "backups"
    folder.mkdir()
    start = dt.date(2026, 12, 2)  # a Wednesday
    for i in range(40):
        (folder / f"ideas-{(start - dt.timedelta(days=i)).isoformat()}.db").write_text("x")
    (folder / "notes.txt").write_text("not a backup")
    (folder / "ideas-latest.db").write_text("not dated")

    backup.prune(folder, keep_daily=7, keep_weekly=4)
    left = sorted(d for d, _f in backup.list_backups(folder))
    newest7 = {start - dt.timedelta(days=i) for i in range(7)}
    assert newest7 <= set(left)
    # Weeks with backups, newest first: Dec 2 (wk 49), Nov 29 (wk 48), Nov 22 (wk 47), Nov 15 (wk 46).
    assert set(left) == newest7 | {dt.date(2026, 11, 22), dt.date(2026, 11, 15)}
    assert (folder / "notes.txt").exists() and (folder / "ideas-latest.db").exists()


def test_cli_backup_and_list(tmp_path, capsys):
    store = _store(tmp_path)
    assert cli.cmd_backup(argparse.Namespace(file=None, list=False), Settings(), store) == 0
    assert "ideas-" in capsys.readouterr().out
    assert cli.cmd_backup(argparse.Namespace(file=None, list=True), Settings(), store) == 0
    assert "MB" in capsys.readouterr().out


class FakeHN:
    def search(self, q, days, tags="(story,comment)"):
        return parse_hits(HN_HITS)


def test_refresh_makes_a_backup_and_survives_a_failed_one(tmp_path, monkeypatch):
    monkeypatch.setenv("WOULDPAY_HOME", str(tmp_path))
    s = Settings(sources=["hn"], hn_phrases=["a"], hn_proof_phrases=[], hn_wish_phrases=[], days=30,
                 count_comments_for_top=0)
    store = Store(tmp_path / "ideas.db")
    pipeline.refresh(s, store, hn=FakeHN())
    assert backup.list_backups(tmp_path / "backups")

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(backup, "backup_now", boom)
    res = pipeline.refresh(s, store, hn=FakeHN(), force=True)
    assert res.posts > 0 and not res.cancelled
    assert store.recent_runs()[0]["status"] in ("ok", "warnings")
