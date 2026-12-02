"""dev.to source: articles by tag (public API, no key). Good for launch and revenue stories."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..models import Post
from .base import PoliteClient

API = "https://dev.to/api/articles"


def parse_articles(items: list[dict[str, Any]]) -> list[Post]:
    out: list[Post] = []
    for a in items:
        try:
            ts = datetime.fromisoformat((a.get("published_at") or "").replace("Z", "+00:00")).timestamp()
        except ValueError:
            ts = 0.0
        tags = a.get("tag_list") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]
        out.append(Post(
            uid=f"devto:{a.get('id')}",
            source="devto",
            community="dev.to #" + (tags[0] if tags else "post"),
            title=(a.get("title") or "").strip(),
            text=(a.get("description") or "").strip(),
            score=int(a.get("positive_reactions_count") or a.get("public_reactions_count") or 0),
            num_comments=int(a.get("comments_count") or 0),
            created_utc=ts,
            url=a.get("url", ""),
            tags=",".join(tags),
        ))
    return out


class DevToSource:
    def __init__(self, interval: float = 1.5, client: PoliteClient | None = None):
        self.http = client or PoliteClient(interval)

    def by_tag(self, tag: str, days: int) -> list[Post]:
        """Top 50 articles with `tag` from the last `days` days (dev.to caps the window at 365).

        Only title and description are kept, not the full article. Raises SourceError on HTTP errors.
        """
        return parse_articles(self.http.get(API, {"tag": tag, "top": max(1, min(days, 365)), "per_page": 50}).json())
