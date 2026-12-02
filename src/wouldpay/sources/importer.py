"""Import posts from files or pasted text (CSV, JSON, Markdown or plain text).

Recognised fields (any others, including author or username fields, are ignored):
title, text/body/content/description, url/link, score/points/upvotes, comments/num_comments,
date/created/created_utc, community/subreddit/forum.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
from datetime import datetime
from pathlib import Path

from ..models import Post

FIELD_ALIASES = {
    "title": ["title", "headline", "subject", "name"],
    "text": ["text", "body", "content", "description", "selftext", "comment", "message"],
    "url": ["url", "link", "permalink", "href"],
    "score": ["score", "points", "upvotes", "votes", "reactions", "likes"],
    "comments": ["comments", "num_comments", "comment_count", "replies", "answers"],
    "date": ["date", "created", "created_utc", "created_at", "published", "time", "timestamp"],
    "community": ["community", "subreddit", "forum", "site", "channel", "group", "source"],
}


def _pick(row: dict, field: str):
    lower = {str(k).strip().lower(): v for k, v in row.items()}
    for alias in FIELD_ALIASES[field]:
        if alias in lower and lower[alias] not in (None, ""):
            return lower[alias]
    return None


def _num(v) -> int:
    try:
        return int(float(str(v).replace(",", "")))
    except (TypeError, ValueError):
        return 0


def _date(v) -> float:
    if v in (None, ""):
        return time.time()
    if isinstance(v, (int, float)) or str(v).replace(".", "").isdigit():
        x = float(v)
        return x / 1000 if x > 1e12 else x
    s = str(v).strip().replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y"):
        try:
            return (datetime.fromisoformat(s) if fmt is None else datetime.strptime(s, fmt)).timestamp()
        except ValueError:
            continue
    return time.time()


def _post(title: str, text: str, label: str, url: str = "", score=0, comments=0, date=None, community=None) -> Post | None:
    title = (title or "").strip()
    text = (text or "").strip()
    if not title and not text:
        return None
    if not title:
        title = text.split("\n", 1)[0][:140]
    uid = "import:" + hashlib.sha1(f"{url}|{title}|{text[:200]}".encode()).hexdigest()[:16]
    return Post(uid=uid, source="import", community=str(community or label)[:40], title=title[:300], text=text[:6000],
                score=_num(score), num_comments=_num(comments), created_utc=_date(date), url=str(url or ""))


def from_rows(rows: list[dict], label: str) -> list[Post]:
    """Posts from dict rows (CSV or JSON), using FIELD_ALIASES. Rows with no title and no text are skipped."""
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        p = _post(_pick(r, "title") or "", _pick(r, "text") or "", label, _pick(r, "url") or "",
                  _pick(r, "score"), _pick(r, "comments"), _pick(r, "date"), _pick(r, "community"))
        if p:
            out.append(p)
    return out


def from_text(text: str, label: str) -> list[Post]:
    """Blocks separated by blank lines (or '---'); first line is the title. URLs in a block become its link."""
    blocks = [b.strip() for b in re.split(r"\n\s*(?:---+\s*)?\n", text) if b.strip()]
    out = []
    for b in blocks:
        lines = b.splitlines()
        title = re.sub(r"^#+\s*", "", lines[0]).strip()
        body = "\n".join(lines[1:]).strip()
        url_m = re.search(r"https?://\S+", b)
        p = _post(title, body, label, url_m.group(0).rstrip(").,") if url_m else "")
        if p:
            out.append(p)
    return out


def parse(content: str | bytes, filename: str = "", label: str | None = None) -> list[Post]:
    """Guess the format (JSON, CSV/TSV, RSS/Atom, else plain text) from the file name and content, then parse it.

    Never contacts the network. Bad JSON falls through to the other formats instead of failing.
    """
    if isinstance(content, bytes):
        content = content.decode("utf-8-sig", errors="replace")
    label = label or (Path(filename).stem if filename else "Imported")
    name = filename.lower()
    stripped = content.lstrip()
    if name.endswith(".json") or stripped.startswith(("[", "{")):
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                data = next((v for v in data.values() if isinstance(v, list)), [data])
            return from_rows(data, label)
        except json.JSONDecodeError:
            pass
    if name.endswith((".csv", ".tsv")) or (not name and "," in stripped.split("\n", 1)[0] and
                                            any(a in stripped.split("\n", 1)[0].lower() for a in ("title", "text", "body"))):
        dialect = "excel-tab" if name.endswith(".tsv") else "excel"
        return from_rows(list(csv.DictReader(io.StringIO(content), dialect=dialect)), label)
    if stripped.startswith("<?xml") or stripped.startswith(("<rss", "<feed")):
        from .feeds import parse_feed
        return parse_feed(content, label)
    return from_text(content, label)
