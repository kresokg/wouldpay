"""Reddit source: public read-only JSON pages, with an RSS fallback.

Only public posts are read. Author names and profile data are never kept.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

from ..models import Post
from .base import PoliteClient, SourceError, clean_html

BASE = "https://www.reddit.com"
OLD = "https://old.reddit.com"

METOO = re.compile(
    r"\b(same here|same problem|same issue|me too|following|\+1|i'?d (also )?(pay|use)|"
    r"following this|commenting to follow|i need this|i'?d buy|take my money|this is me|following\.)\b"
    r"|^\s*(same|this|following|\+1)\s*[.!]*\s*$",
    re.I | re.M,
)


def _post_from_data(d: dict[str, Any]) -> Post | None:
    if d.get("stickied") or d.get("over_18") or d.get("removed_by_category"):
        return None
    title = d.get("title") or ""
    text = d.get("selftext") or ""
    if text in ("[removed]", "[deleted]"):
        text = ""
    return Post(
        uid=f"reddit:{d['id']}",
        source="reddit",
        community=f"r/{d.get('subreddit', '')}",
        title=title.strip(),
        text=text.strip(),
        score=int(d.get("score") or 0),
        num_comments=int(d.get("num_comments") or 0),
        created_utc=float(d.get("created_utc") or 0),
        url=BASE + d.get("permalink", ""),
    )


def parse_listing(payload: dict[str, Any]) -> list[Post]:
    out: list[Post] = []
    for child in payload.get("data", {}).get("children", []):
        if child.get("kind") != "t3":
            continue
        post = _post_from_data(child.get("data", {}))
        if post:
            out.append(post)
    return out


def parse_comments(payload: list[Any], max_comments: int = 40) -> tuple[str, int]:
    """Return (joined top-level comment bodies, number of agreeing comments)."""
    if not isinstance(payload, list) or len(payload) < 2:
        return "", 0
    bodies: list[str] = []
    for child in payload[1].get("data", {}).get("children", []):
        if child.get("kind") != "t1":
            continue
        body = (child.get("data", {}).get("body") or "").strip()
        if body and body not in ("[removed]", "[deleted]"):
            bodies.append(body)
        if len(bodies) >= max_comments:
            break
    metoo = sum(1 for b in bodies if METOO.search(b))
    joined = "\n---\n".join(b[:500] for b in bodies)[:6000]
    return joined, metoo


ATOM = "{http://www.w3.org/2005/Atom}"


def parse_rss(xml_text: str) -> list[Post]:
    out: list[Post] = []
    root = ET.fromstring(xml_text)
    for entry in root.findall(f"{ATOM}entry"):
        raw_id = (entry.findtext(f"{ATOM}id") or "").strip()
        pid = raw_id.split("_", 1)[-1] if "_" in raw_id else raw_id
        link_el = entry.find(f"{ATOM}link")
        link = link_el.get("href", "") if link_el is not None else ""
        cat = entry.find(f"{ATOM}category")
        sub = cat.get("term", "") if cat is not None else ""
        updated = entry.findtext(f"{ATOM}published") or entry.findtext(f"{ATOM}updated") or ""
        try:
            ts = datetime.fromisoformat(updated.replace("Z", "+00:00")).timestamp()
        except ValueError:
            ts = 0.0
        content = clean_html(entry.findtext(f"{ATOM}content"))
        content = re.sub(r"submitted by\s+/u/\S+.*$", "", content, flags=re.S).strip()  # drop author line
        out.append(Post(uid=f"reddit:{pid}", source="reddit", community=f"r/{sub}" if sub else "r/?",
                        title=(entry.findtext(f"{ATOM}title") or "").strip(), text=content,
                        score=0, num_comments=0, created_utc=ts, url=link))
    return out


class RedditSource:
    """Tries www.reddit.com JSON, then old.reddit.com JSON, then the public RSS feeds."""

    def __init__(self, interval: float = 6.0, client: PoliteClient | None = None):
        self.http = client or PoliteClient(interval)
        self.base = BASE
        self.json_blocked = False

    def _json(self, path: str, params: dict) -> Any:
        """Fetch a JSON page from www.reddit.com, switching to old.reddit.com for good after a 403/429.

        If both refuse, sets `json_blocked` so callers fall back to RSS, then re-raises the SourceError.
        """
        try:
            return self.http.get(self.base + path, params).json()
        except SourceError as exc:
            if exc.status not in (403, 429) or self.base == OLD:
                raise
        try:  # some networks are refused on www but allowed on old.reddit.com
            data = self.http.get(OLD + path, params).json()
            self.base = OLD
            return data
        except SourceError as exc:
            if exc.status in (403, 429):
                self.json_blocked = True
            raise

    def _rss(self, path: str, params: dict) -> list[Post]:
        params = {k: v for k, v in params.items() if k != "raw_json"}
        return parse_rss(self.http.get(BASE + path, params).text)

    def subreddit_top(self, sub: str, period: str = "month") -> list[Post]:
        """Top posts of a subreddit for `period` (day/week/month/year), up to 100.

        Uses RSS (no votes or comment counts) once JSON is blocked. Raises SourceError if both fail.
        """
        params = {"t": period, "limit": 100, "raw_json": 1}
        if not self.json_blocked:
            try:
                return parse_listing(self._json(f"/r/{sub}/top.json", params))
            except SourceError:
                if not self.json_blocked:
                    raise
        return self._rss(f"/r/{sub}/top/.rss", params)

    def search(self, query: str, period: str = "month", subreddit: str | None = None) -> list[Post]:
        """Reddit search for `query` over `period`, optionally inside one subreddit (up to 100 posts).

        Same JSON-then-RSS fallback as subreddit_top; raises SourceError if both fail.
        """
        prefix = f"/r/{subreddit}" if subreddit else ""
        params = {"q": query, "sort": "relevance", "t": period, "limit": 100, "raw_json": 1, "type": "link"}
        if subreddit:
            params["restrict_sr"] = 1
        if not self.json_blocked:
            try:
                return parse_listing(self._json(f"{prefix}/search.json", params))
            except SourceError:
                if not self.json_blocked:
                    raise
        return self._rss(f"{prefix}/search/.rss", params)

    def comments(self, post_url: str) -> tuple[str, int]:
        """Top-level comments of a post and how many say "me too". Returns ("", 0) once JSON is blocked."""
        if self.json_blocked:
            return "", 0
        path = post_url.replace(BASE, "").replace(OLD, "").rstrip("/") + ".json"
        return parse_comments(self._json(path, {"limit": 50, "depth": 1, "sort": "top", "raw_json": 1}))
