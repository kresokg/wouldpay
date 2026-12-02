"""Bluesky: public post search (open API, no account). Author handles are never stored."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from ..models import Post
from .base import PoliteClient

API = "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts"


def _ts(value: str | None) -> float:
    try:
        return datetime.fromisoformat((value or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def parse_posts(payload: dict[str, Any]) -> list[Post]:
    out: list[Post] = []
    for p in payload.get("posts", []):
        record = p.get("record") or {}
        text = str(record.get("text") or "").strip()
        uri = str(p.get("uri", ""))  # at://did:plc:xyz/app.bsky.feed.post/abc
        parts = uri.split("/")
        if not text or len(parts) < 5:
            continue
        did, rkey = parts[2], parts[-1]
        first = text.split("\n", 1)[0]
        out.append(Post(
            uid=f"bsky:{rkey}",
            source="bluesky",
            community="Bluesky",
            title=first[:140],
            text=text if len(first) > 140 or "\n" in text else "",
            score=int(p.get("likeCount") or 0) + int(p.get("repostCount") or 0),
            num_comments=int(p.get("replyCount") or 0),
            created_utc=_ts(record.get("createdAt") or p.get("indexedAt")),
            url=f"https://bsky.app/profile/{did}/post/{rkey}",  # a link to the public post (no handle stored)
        ))
    return out


class BlueskySource:
    def __init__(self, interval: float = 2.0, client: PoliteClient | None = None):
        self.http = client or PoliteClient(interval)

    def search(self, query: str, days: int, limit: int = 50) -> list[Post]:
        """Top public posts matching `query` from the last `days` days (up to `limit`).

        No account or key; one request every 2 s by default. Raises SourceError if the search API refuses.
        """
        since = datetime.fromtimestamp(time.time() - days * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        payload = self.http.get(API, {"q": query, "limit": limit, "sort": "top", "since": since}).json()
        return parse_posts(payload)
