"""Web search source (Brave Search API): finds Reddit and forum posts without contacting those sites.

Needs a free Brave Search API key, saved locally in ~/.config/wouldpay/keys.toml (from the
Settings page) or the BRAVE_API_KEY environment variable. Results have titles, snippets and links
but no upvote counts.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import time
import tomllib
from typing import Any

import httpx

from ..config import keys_path
from ..models import Post
from .base import USER_AGENT, PoliteClient, clean_html

API = "https://api.search.brave.com/res/v1/web/search"
REDDIT_ID = re.compile(r"reddit\.com/r/([^/]+)/comments/([a-z0-9]+)", re.I)


def brave_key() -> str | None:
    """The Brave Search key from BRAVE_API_KEY, else keys.toml, else None (a broken keys file counts as none)."""
    key = os.environ.get("BRAVE_API_KEY")
    if key:
        return key
    path = keys_path()
    if path.exists():
        try:
            return tomllib.loads(path.read_text()).get("brave_api_key") or None
        except tomllib.TOMLDecodeError:
            return None
    return None


UNKNOWN_DATE = "date:unknown"  # tag for results without a date (they get a neutral recency, and never "rising")
_AGO = re.compile(r"^(\d+|an?|one)\s+(second|minute|hour|day|week|month|year)s?\s+ago$", re.I)
_UNIT = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 7 * 86400, "month": 30 * 86400,
         "year": 365 * 86400}


def parse_date(value, now: float | None = None) -> float | None:
    """A Brave `page_age` / `age` value as a Unix time: ISO ("2026-11-29T10:00:00"), "3 days ago" or
    "November 29, 2026". None when missing, unreadable or in the future."""
    if not value or not isinstance(value, str):
        return None
    now = now or time.time()
    v = value.strip()
    ts: float | None = None
    m = _AGO.match(v)
    if m:
        n = 1 if m.group(1).lower() in ("a", "an", "one") else int(m.group(1))
        ts = now - n * _UNIT[m.group(2).lower()]
    else:
        try:
            d = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
            ts = (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)).timestamp()
        except ValueError:
            for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
                try:
                    ts = dt.datetime.strptime(v, fmt).replace(tzinfo=dt.timezone.utc).timestamp()
                    break
                except ValueError:
                    continue
    if ts is None or ts > now + 86400:
        return None
    return ts


def parse_results(payload: dict[str, Any]) -> list[Post]:
    """Search results as posts. Reddit links keep their Reddit id, so they merge with posts seen directly.

    The date comes from Brave's `page_age` or `age`. Results without one are stamped with the time of the
    search (so time windows still work) and tagged "date:unknown".
    """
    out: list[Post] = []
    now = time.time()
    for r in (payload.get("web") or {}).get("results", []):
        url = r.get("url", "")
        m = REDDIT_ID.search(url)
        if m:
            uid, community = f"reddit:{m.group(2)}", f"r/{m.group(1)}"
        else:
            uid, community = "web:" + hashlib.sha1(url.encode()).hexdigest()[:16], re.sub(r"^https?://(www\.)?([^/]+).*$", r"\2", url)
        snippets = [clean_html(r.get("description"))] + [clean_html(x) for x in (r.get("extra_snippets") or [])]
        title = re.sub(r"\s*:\s*r/\w+\s*$", "", clean_html(r.get("title")))
        when = parse_date(r.get("page_age"), now) or parse_date(r.get("age"), now)
        out.append(Post(uid=uid, source="search", community=community, title=title, text="\n".join(s for s in snippets if s),
                        score=0, num_comments=0, created_utc=when or now, url=url,
                        tags="" if when else UNKNOWN_DATE))
    return out


class WebSearchSource:
    def __init__(self, interval: float = 1.2, client: PoliteClient | None = None, key: str | None = None):
        self.key = key or brave_key()
        if client is None:
            headers = {"User-Agent": USER_AGENT, "Accept": "application/json", "X-Subscription-Token": self.key or ""}
            client = PoliteClient(interval, client=httpx.Client(headers=headers, timeout=30))
        self.http = client

    @property
    def ready(self) -> bool:
        return bool(self.key)

    def search(self, query: str, days: int) -> list[Post]:
        """Up to 20 results for `query`, with extra snippets. `days` maps to Brave's week/month/year freshness.

        Check `ready` first: without a key Brave refuses and this raises SourceError (as for any HTTP error).
        """
        freshness = "pw" if days <= 7 else "pm" if days <= 31 else "py"
        params = {"q": query, "count": 20, "freshness": freshness, "extra_snippets": "true"}
        return parse_results(self.http.get(API, params).json())

    def raw(self, query: str, count: int = 10) -> dict[str, Any]:
        """Brave's plain answer for one search (titles, links, snippets), for the competitor check."""
        params = {"q": query, "count": count, "extra_snippets": "true"}
        return self.http.get(API, params).json()
