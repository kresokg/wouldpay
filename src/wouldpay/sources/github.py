"""GitHub issues source: feature requests and complaints on popular tools (public data).

Uses the public search API (10 searches/minute without a token). Set GITHUB_TOKEN in your
environment for higher limits; it is read from the environment only, never stored by the app.
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from ..models import Post
from .base import USER_AGENT, PoliteClient

API = "https://api.github.com/search/issues"


def _ts(value: str | None) -> float:
    if not value:
        return 0.0
    from datetime import datetime
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def parse_issues(payload: dict[str, Any]) -> list[Post]:
    out: list[Post] = []
    for it in payload.get("items", []):
        if "pull_request" in it:
            continue
        repo = (it.get("repository_url") or "").split("/repos/")[-1]
        reactions = int((it.get("reactions") or {}).get("total_count") or 0)
        out.append(Post(
            uid=f"gh:{repo}#{it.get('number')}",
            source="github",
            community=repo or "GitHub",
            title=(it.get("title") or "").strip(),
            text=(it.get("body") or "")[:4000],
            score=reactions,
            num_comments=int(it.get("comments") or 0),
            created_utc=_ts(it.get("created_at")),
            url=it.get("html_url", ""),
            metoo=reactions or None,  # 👍 reactions on an issue are "me too" votes
            tags=",".join(str(lb.get("name", "")) for lb in it.get("labels") or [] if isinstance(lb, dict)),
        ))
    return out


def build_query(query: str, days: int, min_reactions: int = 10, labels: str = "", skip_bugs: bool = True) -> str:
    """GitHub search syntax: `label:a,b` means a OR b; `-label:bug` leaves bug reports out."""
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))
    q = f"{query} is:issue reactions:>={min_reactions} created:>={since}"
    if labels.strip():
        q += f" label:{labels.strip()}"
    if skip_bugs:
        q += " -label:bug"
    return q


class GitHubSource:
    def __init__(self, interval: float = 7.0, client: PoliteClient | None = None):
        if client is None:
            headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
            token = os.environ.get("GITHUB_TOKEN")
            if token:
                headers["Authorization"] = f"Bearer {token}"
                interval = 2.5
            client = PoliteClient(interval, client=httpx.Client(headers=headers, timeout=30, follow_redirects=True))
        self.http = client

    def search(self, query: str, days: int, min_reactions: int = 10, labels: str = "", skip_bugs: bool = True) -> list[Post]:
        """Issues (not pull requests) matching `query` created in the last `days` days with at least
        `min_reactions` reactions, most-reacted first (up to 50).

        One search every 7 s without GITHUB_TOKEN (2.5 s with it). Raises SourceError on refusal or rate limit.
        """
        q = build_query(query, days, min_reactions, labels, skip_bugs)
        return parse_issues(self.http.get(API, {"q": q, "sort": "reactions", "order": "desc", "per_page": 50}).json())
