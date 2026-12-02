"""Hacker News source via the free, open Algolia HN Search API (no key needed)."""

from __future__ import annotations

import time
from typing import Any

from ..models import Post
from .base import PoliteClient, clean_html

API = "https://hn.algolia.com/api/v1/search"
ITEM = "https://news.ycombinator.com/item?id="


def _community(tags: list[str]) -> str:
    if "ask_hn" in tags:
        return "Ask HN"
    if "show_hn" in tags:
        return "Show HN"
    return "HN"


def parse_hits(payload: dict[str, Any]) -> list[Post]:
    out: list[Post] = []
    for h in payload.get("hits", []):
        tags = h.get("_tags", [])
        is_comment = "comment" in tags
        if is_comment:
            text = clean_html(h.get("comment_text"))
            title = h.get("story_title") or "(comment)"
            url = ITEM + str(h.get("objectID"))
        else:
            text = clean_html(h.get("story_text"))
            title = h.get("title") or ""
            url = ITEM + str(h.get("objectID"))
        if not (title or text):
            continue
        out.append(Post(
            uid=f"hn:{h.get('objectID')}",
            source="hn",
            community=_community(tags) if not is_comment else "HN comment",
            title=title.strip(),
            text=text,
            score=int(h.get("points") or 0),
            num_comments=int(h.get("num_comments") or 0),
            created_utc=float(h.get("created_at_i") or 0),
            url=url,
            kind="comment" if is_comment else "post",
        ))
    return out


class HackerNewsSource:
    def __init__(self, interval: float = 1.0, client: PoliteClient | None = None):
        self.http = client or PoliteClient(interval)

    def search(self, query: str, days: int, tags: str = "(story,comment)") -> list[Post]:
        """Stories and comments matching `query` from the last `days` days, up to 100 hits per call.

        No key needed; one request per second by default. Raises SourceError if Algolia cannot be reached.
        """
        params = {
            "query": query,
            "tags": tags,
            "numericFilters": f"created_at_i>{int(time.time() - days * 86400)}",
            "hitsPerPage": 100,
        }
        return parse_hits(self.http.get(API, params).json())
