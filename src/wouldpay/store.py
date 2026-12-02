"""Local SQLite storage shared by the CLI, web app and MCP server."""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

from .config import data_dir
from .models import Post

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    uid TEXT PRIMARY KEY, source TEXT, community TEXT, title TEXT, text TEXT,
    score INTEGER, num_comments INTEGER, created_utc REAL, url TEXT, kind TEXT,
    comments_text TEXT DEFAULT '', metoo INTEGER, fetched_at REAL
);
CREATE INDEX IF NOT EXISTS posts_created ON posts(created_utc);
CREATE TABLE IF NOT EXISTS fetch_log (url TEXT PRIMARY KEY, fetched_at REAL, ok INTEGER);
CREATE TABLE IF NOT EXISTS notebook (
    idea_id TEXT PRIMARY KEY, label TEXT, status TEXT DEFAULT 'looking', note TEXT DEFAULT '',
    link TEXT DEFAULT '', snapshot TEXT DEFAULT '{}', starred_at REAL, updated_at REAL
);
CREATE TABLE IF NOT EXISTS hidden (
    uid TEXT PRIMARY KEY, idea_id TEXT, label TEXT, reason TEXT DEFAULT '', by TEXT DEFAULT 'you',
    state TEXT DEFAULT 'hidden', at REAL
);
CREATE TABLE IF NOT EXISTS refresh_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, started REAL, seconds REAL, trigger TEXT, status TEXT, data TEXT
);
CREATE TABLE IF NOT EXISTS refresh_lock (
    id INTEGER PRIMARY KEY CHECK (id = 1), token TEXT, pid INTEGER, trigger TEXT, started REAL, beat REAL,
    progress TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS analyses (
    idea_id TEXT, kind TEXT, provider TEXT, content TEXT, created_at REAL,
    PRIMARY KEY (idea_id, kind)
);
CREATE TABLE IF NOT EXISTS trustmrr (
    name TEXT, category TEXT, description TEXT, mrr REAL, revenue_30d REAL, website TEXT, fetched_at REAL,
    PRIMARY KEY (name, category)
);
CREATE TABLE IF NOT EXISTS my_ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, created_at REAL
);
CREATE TABLE IF NOT EXISTS announced (
    idea_id TEXT, key TEXT, at REAL, PRIMARY KEY (idea_id, key)
);
CREATE TABLE IF NOT EXISTS idea_days (
    idea_id TEXT, day TEXT, posts INTEGER, PRIMARY KEY (idea_id, day)
);
"""

STATUSES = ["looking", "validating", "building", "parked"]
KEEP_RUNS = 10  # refresh reports kept in the database
LOCK_STALE_SECONDS = 15 * 60  # a lock whose holder sent no sign of life for this long is taken over

# Which fetch-log keys belong to which source (keys look like "hn:query" or "se:site:query").
SOURCE_KEYS = {"reddit": ("reddit:", "comments:"), "hn": ("hn:",), "stackexchange": ("se:",), "github": ("gh:",),
               "devto": ("devto:",), "search": ("web:",), "bluesky": ("bluesky:",), "appstore": ("appstore:",),
               "feed": ("feed:",), "trustmrr": ("trustmrr:",)}

_POST_COLS = ["uid", "source", "community", "title", "text", "score", "num_comments",
              "created_utc", "url", "kind", "comments_text", "metoo", "tags"]
_MIGRATIONS = [("posts", "tags", "TEXT DEFAULT ''"), ("posts", "first_seen", "REAL")]


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "ideas.db"
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        for table, col, decl in _MIGRATIONS:
            cols = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            if col not in cols:
                with self.db:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
                    if col == "first_seen":
                        self.db.execute("UPDATE posts SET first_seen = fetched_at")

    # ---- posts -------------------------------------------------------
    def upsert_posts(self, posts: list[Post]) -> int:
        return self.upsert_posts_counted(posts)[0]

    def upsert_posts_counted(self, posts: list[Post]) -> tuple[int, int]:
        """Save posts. Returns (saved, new), where new counts posts never seen before."""
        now = time.time()
        new = 0
        with self.db:
            for p in posts:
                old = self.db.execute("SELECT comments_text, metoo, first_seen, tags FROM posts WHERE uid=?",
                                      (p.uid,)).fetchone()
                comments_text, metoo = p.comments_text, p.metoo
                if old is not None and not comments_text:
                    comments_text, metoo = old["comments_text"], old["metoo"] if metoo is None else metoo
                new += old is None
                first_seen = old["first_seen"] if old is not None and old["first_seen"] else now
                tags = p.tags or ""
                if old is not None and old["tags"]:  # a branch tag stays when another search finds the post again
                    kept = [t for t in old["tags"].split(",") if t.startswith("branch:") and t not in tags.split(",")]
                    tags = ",".join([t for t in [tags, *kept] if t])
                self.db.execute(
                    f"INSERT OR REPLACE INTO posts ({','.join(_POST_COLS)}, fetched_at, first_seen) "
                    f"VALUES ({','.join('?' * len(_POST_COLS))}, ?, ?)",
                    (p.uid, p.source, p.community, p.title, p.text, p.score, p.num_comments,
                     p.created_utc, p.url, p.kind, comments_text, metoo, tags, now, first_seen),
                )
        return len(posts), new

    def set_comments(self, uid: str, comments_text: str, metoo: int) -> None:
        with self.db:
            self.db.execute("UPDATE posts SET comments_text=?, metoo=? WHERE uid=?", (comments_text, metoo, uid))

    def posts_since(self, days: float) -> list[Post]:
        cutoff = time.time() - days * 86400
        rows = self.db.execute("SELECT * FROM posts WHERE created_utc >= ?", (cutoff,)).fetchall()
        return [self._row_to_post(r) for r in rows]

    def get_post(self, uid: str) -> Post | None:
        r = self.db.execute("SELECT * FROM posts WHERE uid=?", (uid,)).fetchone()
        return self._row_to_post(r) if r else None

    def new_posts_since(self, ts: float) -> list[Post]:
        """Posts seen for the first time at or after `ts` (used for watch-word notifications)."""
        rows = self.db.execute("SELECT * FROM posts WHERE first_seen >= ?", (ts,)).fetchall()
        return [self._row_to_post(r) for r in rows]

    def search_posts(self, query: str, limit: int = 200) -> tuple[int, list[Post]]:
        """Plain text search over every stored post. Returns (total matches, first `limit`)."""
        like = f"%{query.strip()}%"
        where = "title LIKE ? OR text LIKE ? OR comments_text LIKE ?"
        total = self.db.execute(f"SELECT COUNT(*) FROM posts WHERE {where}", (like, like, like)).fetchone()[0]
        rows = self.db.execute(f"SELECT * FROM posts WHERE {where} ORDER BY created_utc DESC LIMIT ?",
                               (like, like, like, limit)).fetchall()
        return total, [self._row_to_post(r) for r in rows]

    def groups(self, source: str) -> list[tuple[str, int]]:
        """Communities of one source with post counts (e.g. each import or feed)."""
        return [(r[0], r[1]) for r in self.db.execute(
            "SELECT community, COUNT(*) FROM posts WHERE source=? GROUP BY community ORDER BY 2 DESC", (source,))]

    def delete_posts(self, source: str, community: str | None = None) -> int:
        """Delete stored posts of a source (optionally one community). Returns how many were deleted."""
        with self.db:
            if community is None:
                cur = self.db.execute("DELETE FROM posts WHERE source=?", (source,))
            else:
                cur = self.db.execute("DELETE FROM posts WHERE source=? AND community=?", (source, community))
        return cur.rowcount

    def count_by_source(self) -> dict[str, int]:
        return {r[0]: r[1] for r in self.db.execute("SELECT source, COUNT(*) FROM posts GROUP BY source")}

    def count_posts(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]

    @staticmethod
    def _row_to_post(r: sqlite3.Row) -> Post:
        p = Post(**{c: (r[c] if r[c] is not None or c != "tags" else "") for c in _POST_COLS})
        p.first_seen = r["first_seen"] if "first_seen" in r.keys() else None
        return p

    # ---- fetch cache -------------------------------------------------
    def fresh(self, url: str, max_age_hours: float) -> bool:
        r = self.db.execute("SELECT fetched_at FROM fetch_log WHERE url=? AND ok=1", (url,)).fetchone()
        return bool(r) and (time.time() - r[0]) < max_age_hours * 3600

    def log_fetch(self, url: str, ok: bool) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO fetch_log VALUES (?,?,?)", (url, time.time(), int(ok)))

    def fetched_at(self, url: str) -> float | None:
        """When this job last succeeded (None if never, or if its last try failed)."""
        r = self.db.execute("SELECT fetched_at FROM fetch_log WHERE url=? AND ok=1", (url,)).fetchone()
        return r[0] if r else None

    def forget_fetches(self, source: str | None = None) -> None:
        """Drop the download cache (all, or one source's), so the next refresh collects that data again."""
        with self.db:
            if source is None:
                self.db.execute("DELETE FROM fetch_log WHERE url NOT IN ('reddit:blocked')")
            else:
                for prefix in SOURCE_KEYS.get(source, ()):
                    self.db.execute("DELETE FROM fetch_log WHERE url LIKE ?", (prefix + "%",))

    # ---- refresh lock and reports --------------------------------------
    def acquire_refresh_lock(self, trigger: str) -> str | None:
        """Take the refresh lock. Returns a token, or None if another refresh is running
        (in this app, the command line or the daily timer)."""
        now = time.time()
        token = uuid.uuid4().hex
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT * FROM refresh_lock WHERE id=1").fetchone()
            if row is not None and _alive(row["pid"]) and now - (row["beat"] or 0) < LOCK_STALE_SECONDS:
                return None
            self.db.execute("INSERT OR REPLACE INTO refresh_lock VALUES (1,?,?,?,?,?,'')",
                            (token, os.getpid(), trigger, now, now))
        return token

    def beat_refresh_lock(self, token: str, progress: str = "") -> None:
        """Sign of life from the running refresh, with its progress text for other windows to show."""
        with self.db:
            self.db.execute("UPDATE refresh_lock SET beat=?, progress=? WHERE id=1 AND token=?",
                            (time.time(), progress[:200], token))

    def release_refresh_lock(self, token: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM refresh_lock WHERE id=1 AND token=?", (token,))

    def refresh_running(self) -> dict | None:
        """The refresh that holds the lock right now (any program), or None."""
        row = self.db.execute("SELECT * FROM refresh_lock WHERE id=1").fetchone()
        if row is None or not _alive(row["pid"]) or time.time() - (row["beat"] or 0) >= LOCK_STALE_SECONDS:
            return None
        return dict(row)

    def save_run(self, started: float, seconds: float, trigger: str, status: str, data: dict) -> None:
        with self.db:
            self.db.execute("INSERT INTO refresh_runs (started, seconds, trigger, status, data) VALUES (?,?,?,?,?)",
                            (started, seconds, trigger, status, json.dumps(data)))
            self.db.execute("DELETE FROM refresh_runs WHERE id NOT IN "
                            "(SELECT id FROM refresh_runs ORDER BY id DESC LIMIT ?)", (KEEP_RUNS,))

    def recent_runs(self, limit: int = KEEP_RUNS) -> list[dict]:
        """Newest first. Each: started, seconds, trigger, status and data (the per-source report)."""
        out = []
        for r in self.db.execute("SELECT * FROM refresh_runs ORDER BY id DESC LIMIT ?", (limit,)):
            d = dict(r)
            try:
                d["data"] = json.loads(d["data"] or "{}")
            except ValueError:
                d["data"] = {}
            out.append(d)
        return out

    # ---- clean-up -----------------------------------------------------
    def kept_uids(self) -> set[str]:
        """Posts that clean-up never deletes: those behind a starred idea or a saved AI answer."""
        return self.saved_idea_ids()

    def delete_older_than(self, days: float) -> int:
        """Delete downloaded posts created more than `days` ago (imports and starred ideas are kept)."""
        cutoff = time.time() - days * 86400
        keep = self.kept_uids()
        with self.db:
            uids = [r[0] for r in self.db.execute(
                "SELECT uid FROM posts WHERE created_utc < ? AND source != 'import'", (cutoff,)) if r[0] not in keep]
            self.db.executemany("DELETE FROM posts WHERE uid=?", [(u,) for u in uids])
        return len(uids)

    def delete_source(self, source: str) -> int:
        """Delete every post of one source (starred ideas are kept) and forget its download cache."""
        keep = self.kept_uids()
        with self.db:
            uids = [r[0] for r in self.db.execute("SELECT uid FROM posts WHERE source=?", (source,)) if r[0] not in keep]
            self.db.executemany("DELETE FROM posts WHERE uid=?", [(u,) for u in uids])
        self.forget_fetches(source)
        return len(uids)

    def delete_downloaded(self) -> int:
        """Delete all downloaded posts. Imported posts, the notebook, the hidden list and AI answers stay."""
        keep = self.kept_uids()
        with self.db:
            uids = [r[0] for r in self.db.execute("SELECT uid FROM posts WHERE source != 'import'") if r[0] not in keep]
            self.db.executemany("DELETE FROM posts WHERE uid=?", [(u,) for u in uids])
        self.forget_fetches()
        return len(uids)

    def size_bytes(self) -> int:
        """Size of the database on disk, with its write-ahead log."""
        total = 0
        for suffix in ("", "-wal"):
            try:
                total += os.path.getsize(str(self.path) + suffix)
            except OSError:
                pass
        return total

    def compact(self) -> int:
        """Shrink the database file after deleting. Returns the bytes freed."""
        before = self.size_bytes()
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.db.execute("VACUUM")
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return max(0, before - self.size_bytes())

    def last_refresh(self) -> float | None:
        r = self.db.execute("SELECT MAX(fetched_at) FROM fetch_log WHERE ok=1").fetchone()
        return r[0] if r and r[0] else None

    # ---- notebook ----------------------------------------------------
    def star(self, idea_id: str, label: str, link: str = "", snapshot: dict | None = None) -> None:
        now = time.time()
        with self.db:
            self.db.execute(
                "INSERT INTO notebook (idea_id, label, link, snapshot, starred_at, updated_at) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(idea_id) DO UPDATE SET label=excluded.label, link=excluded.link, "
                "snapshot=excluded.snapshot, updated_at=excluded.updated_at",
                (idea_id, label, link, json.dumps(snapshot or {}), now, now),
            )

    def unstar(self, idea_id: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM notebook WHERE idea_id=?", (idea_id,))

    def update_note(self, idea_id: str, note: str | None = None, status: str | None = None) -> None:
        if status is not None and status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        with self.db:
            if note is not None:
                self.db.execute("UPDATE notebook SET note=?, updated_at=? WHERE idea_id=?", (note, time.time(), idea_id))
            if status is not None:
                self.db.execute("UPDATE notebook SET status=?, updated_at=? WHERE idea_id=?", (status, time.time(), idea_id))

    def notebook(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM notebook ORDER BY updated_at DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["snapshot"] = json.loads(d.get("snapshot") or "{}")
            out.append(d)
        return out

    def starred_ids(self) -> set[str]:
        return {r[0] for r in self.db.execute("SELECT idea_id FROM notebook")}

    # ---- hidden ideas --------------------------------------------------
    def hide(self, uids: list[str], idea_id: str, label: str, reason: str = "", by: str = "you") -> None:
        now = time.time()
        with self.db:
            for uid in uids:
                self.db.execute("INSERT OR REPLACE INTO hidden VALUES (?,?,?,?,?,?,?)",
                                (uid, idea_id, label, reason, by, "hidden", now))

    def keep(self, uids: list[str], idea_id: str = "", label: str = "") -> None:
        """Show posts again, also when a noise filter or the AI would hide them."""
        now = time.time()
        with self.db:
            for uid in uids:
                self.db.execute("INSERT OR REPLACE INTO hidden VALUES (?,?,?,?,?,?,?)",
                                (uid, idea_id, label, "", "you", "kept", now))

    def unhide_idea(self, idea_id: str) -> list[str]:
        rows = self.db.execute("SELECT uid FROM hidden WHERE idea_id=? AND state='hidden'", (idea_id,)).fetchall()
        uids = [r[0] for r in rows] or [idea_id]
        self.keep(uids, idea_id)
        return uids

    def delete_hidden(self, uids: list[str], idea_id: str, label: str = "") -> None:
        """Delete hidden posts for good. They are removed from the database and stay out after a refresh."""
        now = time.time()
        with self.db:
            for uid in dict.fromkeys([*uids, idea_id]):
                self.db.execute("INSERT OR REPLACE INTO hidden VALUES (?,?,?,?,?,?,?)",
                                (uid, idea_id, label, "deleted by you", "you", "deleted", now))
            self.db.executemany("DELETE FROM posts WHERE uid=?", [(u,) for u in uids])

    def hidden_rows(self) -> dict[str, dict]:
        return {r["uid"]: dict(r) for r in self.db.execute("SELECT * FROM hidden")}

    # ---- AI analyses -------------------------------------------------
    def save_analysis(self, idea_id: str, kind: str, provider: str, content: str) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO analyses VALUES (?,?,?,?,?)",
                            (idea_id, kind, provider, content, time.time()))

    def get_analysis(self, idea_id: str, kind: str) -> dict | None:
        r = self.db.execute("SELECT * FROM analyses WHERE idea_id=? AND kind=?", (idea_id, kind)).fetchone()
        return dict(r) if r else None

    def analyses(self, kind: str) -> dict[str, dict]:
        return {r["idea_id"]: dict(r) for r in self.db.execute("SELECT * FROM analyses WHERE kind=?", (kind,))}

    # ---- TrustMRR (verified revenue; local only, see sources/trustmrr.py) -------------
    def replace_trustmrr(self, rows: list[dict]) -> None:
        """Swap in this week's startups (name, category, description, MRR, revenue, website only)."""
        now = time.time()
        with self.db:
            self.db.execute("DELETE FROM trustmrr")
            self.db.executemany("INSERT OR REPLACE INTO trustmrr VALUES (?,?,?,?,?,?,?)",
                                [(r["name"], r.get("category") or "", r.get("description") or "", r.get("mrr"),
                                  r.get("revenue_30d"), r.get("website") or "", now) for r in rows])

    def trustmrr_rows(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM trustmrr")]

    def clear_trustmrr(self) -> int:
        """Delete all TrustMRR data and its download date (for when the key is removed)."""
        with self.db:
            n = self.db.execute("DELETE FROM trustmrr").rowcount
            self.db.execute("DELETE FROM fetch_log WHERE url LIKE 'trustmrr:%'")
        return n

    # ---- your own ideas (brain/mine.py) -----------------------------------
    def add_my_ideas(self, texts: list[str]) -> int:
        """Save idea notes (a note already saved with the same text is skipped). Returns how many were added."""
        have = {r[0] for r in self.db.execute("SELECT text FROM my_ideas")}
        new = [t for t in dict.fromkeys(texts) if t and t not in have]
        with self.db:
            self.db.executemany("INSERT INTO my_ideas (text, created_at) VALUES (?, ?)", [(t, time.time()) for t in new])
        return len(new)

    def my_ideas(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM my_ideas ORDER BY id")]

    def delete_my_idea(self, note_id: int) -> None:
        with self.db:
            self.db.execute("DELETE FROM my_ideas WHERE id=?", (note_id,))

    # ---- alerts already shown (alerts.py) ---------------------------------
    def announced_keys(self) -> set[tuple[str, str]]:
        return {(r[0], r[1]) for r in self.db.execute("SELECT idea_id, key FROM announced")}

    def mark_announced(self, keys: list[tuple[str, str]]) -> None:
        now = time.time()
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO announced VALUES (?,?,?)", [(i, k, now) for i, k in keys])
            self.db.execute("DELETE FROM announced WHERE at < ?", (now - 365 * 86400,))

    # ---- trend snapshots ---------------------------------------------
    def save_idea_days(self, counts: dict[str, dict[str, int]], keep_days: int = 63) -> None:
        """Save posts per idea per day (see brain/trend.py). A saved count never goes down, so posts that
        fall outside the time window still count. Days older than `keep_days` are dropped."""
        cutoff = time.strftime("%Y-%m-%d", time.gmtime(time.time() - keep_days * 86400))
        with self.db:
            self.db.executemany(
                "INSERT INTO idea_days VALUES (?,?,?) ON CONFLICT(idea_id, day) DO UPDATE SET "
                "posts = MAX(posts, excluded.posts)",
                [(iid, day, n) for iid, days in counts.items() for day, n in days.items() if day >= cutoff])
            self.db.execute("DELETE FROM idea_days WHERE day < ?", (cutoff,))

    def idea_days(self) -> dict[str, dict[str, int]]:
        """idea id -> {day: posts} from earlier refreshes."""
        out: dict[str, dict[str, int]] = {}
        for r in self.db.execute("SELECT idea_id, day, posts FROM idea_days"):
            out.setdefault(r[0], {})[r[1]] = r[2]
        return out

    # ---- idea ids ----------------------------------------------------
    def saved_idea_ids(self) -> set[str]:
        """Idea ids that have a star or a saved AI answer."""
        return {r[0] for r in self.db.execute("SELECT idea_id FROM notebook UNION SELECT idea_id FROM analyses")}

    def move_idea_ids(self, moves: dict[str, str]) -> None:
        """Move stars and AI answers from an old idea id to the new one (an idea's id is its lead post,
        which can change after a refresh). If the new id already has its own entry, that entry is kept."""
        if not moves:
            return
        with self.db:
            for old, new in moves.items():
                for table in ("notebook", "analyses"):
                    self.db.execute(f"UPDATE OR IGNORE {table} SET idea_id=? WHERE idea_id=?", (new, old))

    def change_stamp(self) -> tuple:
        """Changes whenever the idea list may look different: a refresh, new or deleted posts, a hide or
        show-again, or a new AI answer. Also catches changes made by the CLI or the AI plugins."""
        return self.db.execute(
            "SELECT (SELECT MAX(fetched_at) FROM fetch_log WHERE ok=1), (SELECT COUNT(*) FROM posts), "
            "(SELECT COUNT(*) FROM hidden), (SELECT MAX(at) FROM hidden), "
            "(SELECT COUNT(*) FROM analyses), (SELECT MAX(created_at) FROM analyses)").fetchone()[:]

    # ---- backup -------------------------------------------------------
    def export_user_data(self) -> dict:
        """Everything you made yourself (notebook, hidden list, AI answers, your own ideas). Posts can be downloaded again."""
        return {
            "app": "wouldpay", "version": 1, "exported_at": time.time(),
            "notebook": [dict(r) for r in self.db.execute("SELECT * FROM notebook")],
            "hidden": [dict(r) for r in self.db.execute("SELECT * FROM hidden")],
            "analyses": [dict(r) for r in self.db.execute("SELECT * FROM analyses")],
            "my_ideas": [r["text"] for r in self.my_ideas()],
            "imported_posts": [dict(r) for r in self.db.execute(
                f"SELECT {','.join(_POST_COLS)} FROM posts WHERE source='import'")],
        }

    def import_user_data(self, data: dict) -> dict[str, int]:
        if data.get("app") != "wouldpay":
            raise ValueError("This is not a WouldPay backup file.")
        counts = {}
        with self.db:
            for table, cols in (("notebook", ["idea_id", "label", "status", "note", "link", "snapshot", "starred_at", "updated_at"]),
                                ("hidden", ["uid", "idea_id", "label", "reason", "by", "state", "at"]),
                                ("analyses", ["idea_id", "kind", "provider", "content", "created_at"])):
                rows = data.get(table) or []
                for r in rows:
                    self.db.execute(f"INSERT OR REPLACE INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                                    [r.get(c) for c in cols])
                counts[table] = len(rows)
        counts["my_ideas"] = self.add_my_ideas([str(t) for t in data.get("my_ideas") or [] if isinstance(t, str)])
        posts = [Post(**{c: r.get(c) for c in _POST_COLS if c in r}) for r in data.get("imported_posts") or []]
        counts["imported_posts"] = self.upsert_posts(posts)
        return counts


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
