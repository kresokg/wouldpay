"""Stack Exchange source (free, open API; content is CC BY-SA licensed).

Good sites for "is there a tool that…" questions: softwarerecs, superuser, webapps.
No key needed (300 requests/day per IP). Author data is never kept.
"""

from __future__ import annotations

import time
from typing import Any

from ..models import Post
from .base import PoliteClient, clean_html

API = "https://api.stackexchange.com/2.3/search/advanced"


def parse_items(payload: dict[str, Any], site: str) -> list[Post]:
    out: list[Post] = []
    for q in payload.get("items", []):
        out.append(Post(
            uid=f"se:{site}:{q.get('question_id')}",
            source="stackexchange",
            community=f"SE {site}",
            title=clean_html(q.get("title")),
            text=clean_html(q.get("body"))[:4000],
            score=int(q.get("score") or 0) + int(q.get("view_count") or 0) // 500,
            num_comments=int(q.get("answer_count") or 0),
            created_utc=float(q.get("creation_date") or 0),
            url=q.get("link", ""),
            tags=",".join((["answered"] if q.get("accepted_answer_id") else []) + list(q.get("tags") or [])),
        ))
    return out


class StackExchangeSource:
    def __init__(self, interval: float = 1.5, client: PoliteClient | None = None):
        self.http = client or PoliteClient(interval)

    def search(self, query: str, site: str, days: int) -> list[Post]:
        """Most-voted questions on one `site` matching `query` from the last `days` days (up to 50, with body).

        Honours the API's `backoff` hint (up to 30 s) before the next call. Raises SourceError on HTTP errors,
        e.g. when the 300 requests/day quota is used up.
        """
        params = {
            "order": "desc", "sort": "votes", "q": query, "site": site, "pagesize": 50,
            "fromdate": int(time.time() - days * 86400), "filter": "withbody",
        }
        payload = self.http.get(API, params).json()
        if payload.get("backoff"):
            time.sleep(min(int(payload["backoff"]), 30))
        return parse_items(payload, site)
