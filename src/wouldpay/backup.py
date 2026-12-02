"""Automatic daily copies of the database (ideas.db) in a `backups` folder next to it.

One copy per day, made with SQLite's own backup API from a separate connection, so it is safe while the
web app is running (WAL mode) and uses little memory. Old copies are pruned: the newest `keep_daily`
files are kept, plus the newest file of each of the `keep_weekly` most recent ISO weeks.
To restore: stop the app, copy a backup over ideas.db and delete ideas.db-wal and ideas.db-shm.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
from pathlib import Path

NAME = re.compile(r"^ideas-(\d{4}-\d{2}-\d{2})\.db$")


def _db_path(store_or_path) -> Path:
    return Path(getattr(store_or_path, "path", store_or_path))


def backup_dir(store_or_path) -> Path:
    """The `backups` folder next to the database."""
    return _db_path(store_or_path).parent / "backups"


def list_backups(folder: Path) -> list[tuple[dt.date, Path]]:
    """Backup files in `folder` (only ideas-YYYY-MM-DD.db), newest first."""
    out = []
    if folder.is_dir():
        for f in folder.iterdir():
            m = NAME.match(f.name)
            if m and f.is_file():
                try:
                    out.append((dt.date.fromisoformat(m.group(1)), f))
                except ValueError:
                    continue
    return sorted(out, reverse=True)


def prune(folder: Path, keep_daily: int = 7, keep_weekly: int = 4) -> list[Path]:
    """Delete old backups. Keeps the newest `keep_daily` files and the newest file of each of the
    `keep_weekly` most recent ISO weeks that have a backup. Returns the deleted files."""
    files = list_backups(folder)
    keep = {f for _d, f in files[:keep_daily]}
    weeks: list[tuple[int, int]] = []
    for day, f in files:  # newest first, so the first file seen in a week is its newest
        week = tuple(day.isocalendar())[:2]
        if week not in weeks:
            if len(weeks) >= keep_weekly:
                break
            weeks.append(week)
            keep.add(f)
    gone = []
    for _d, f in files:
        if f not in keep:
            f.unlink(missing_ok=True)
            gone.append(f)
    return gone


def backup_now(store_or_path, keep_daily: int = 7, keep_weekly: int = 4, today: dt.date | None = None) -> Path | None:
    """Copy the database to backups/ideas-YYYY-MM-DD.db, unless today's copy exists, then prune.

    Returns the path of today's backup, or None when the database is not a file (e.g. ":memory:").
    """
    src = _db_path(store_or_path)
    if not src.is_file():
        return None
    folder = backup_dir(src)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"ideas-{(today or dt.date.today()).isoformat()}.db"
    if not target.exists():
        tmp = target.with_suffix(".db.tmp")
        tmp.unlink(missing_ok=True)
        source = sqlite3.connect(src, timeout=30)
        try:
            dest = sqlite3.connect(tmp)
            try:
                source.backup(dest, pages=256)
            finally:
                dest.close()
        finally:
            source.close()
        os.replace(tmp, target)
    prune(folder, keep_daily, keep_weekly)
    return target
