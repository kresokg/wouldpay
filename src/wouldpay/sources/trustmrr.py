"""TrustMRR: startups with revenue verified from their payment provider (official API, your own key).

Off and silent until a key exists: `trustmrr_api_key` in ~/.config/wouldpay/keys.toml (Settings has a field for it)
or the TRUSTMRR_API_KEY environment variable.

Only the list endpoint is used (never the per-startup detail endpoint). From each startup only its name,
category, description, MRR, last-30-days revenue and website are kept; founder handles and anything else about
people are dropped. Standard keys allow 10 requests a minute: requests are spaced 6.5 s apart and the
X-RateLimit headers are obeyed. The app asks once a week, one page (10 startups) per relevant category.
TrustMRR's acceptable-use policy forbids republishing its data, so it stays on this computer and is not sent to
AI tools.
"""

from __future__ import annotations

import os
import time
import tomllib
from typing import Any

import httpx

from ..config import keys_path
from .base import USER_AGENT, SourceError

API = "https://trustmrr.com/api/v1/startups"
INTERVAL = 6.5  # seconds between requests: under 10 a minute
MAX_WAIT = 65.0  # never sleep longer than this for a rate-limit reset
# Our idea categories (and branch packs) -> TrustMRR categories asked for
CATEGORY_MAP = {
    "marketing": ["marketing", "social-media"], "automation": ["productivity", "no-code"], "sales": ["sales"],
    "ecommerce": ["ecommerce"], "finance": ["fintech"], "developer": ["developer-tools"],
    "operations": ["productivity", "customer-support"], "real-estate": ["real-estate"], "tutoring": ["education"],
    "fitness": ["health-fitness"], "law": ["legal"], "clinics": ["health-fitness"],
}
ALWAYS = ["saas", "ai"]  # asked every time
KEEP = ("name", "category", "description", "website")


def trustmrr_key() -> str | None:
    """The key from TRUSTMRR_API_KEY, else keys.toml, else None (a broken keys file counts as none)."""
    key = os.environ.get("TRUSTMRR_API_KEY")
    if key:
        return key
    path = keys_path()
    if path.exists():
        try:
            return tomllib.loads(path.read_text()).get("trustmrr_api_key") or None
        except tomllib.TOMLDecodeError:
            return None
    return None


def categories_for(idea_categories: list[str] | set[str], branches: list[str] | None = None) -> list[str]:
    """TrustMRR categories to ask for, from our categories and switched-on branch packs (no repeats)."""
    out = list(ALWAYS)
    for c in [*idea_categories, *(branches or [])]:
        for t in CATEGORY_MAP.get(c, []):
            if t not in out:
                out.append(t)
    return out


def _usd(cents) -> float | None:
    return round(cents / 100, 2) if isinstance(cents, (int, float)) else None


def parse_startups(payload: dict[str, Any]) -> list[dict]:
    """Only the fields we keep. Money comes in USD cents and is turned into dollars."""
    out = []
    for s in payload.get("data") or []:
        if not isinstance(s, dict) or not s.get("name"):
            continue
        rev = s.get("revenue") if isinstance(s.get("revenue"), dict) else {}
        row = {k: (str(s.get(k))[:300] if s.get(k) is not None else "") for k in KEEP}
        row["mrr"] = _usd(rev.get("mrr"))
        row["revenue_30d"] = _usd(rev.get("last30Days"))
        if row["website"] and not row["website"].startswith(("https://", "http://")):
            row["website"] = "https://" + row["website"]
        out.append(row)
    return out


class TrustMRRSource:
    def __init__(self, key: str | None = None, client: httpx.Client | None = None, interval: float = INTERVAL,
                 sleep=time.sleep):
        self.key = key or trustmrr_key()
        self.http = client or httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                                                "Authorization": f"Bearer {self.key or ''}"})
        self.interval = interval
        self.sleep = sleep
        self._next = 0.0

    @property
    def ready(self) -> bool:
        return bool(self.key)

    def _wait_reset(self, headers) -> None:
        try:
            reset = float(headers.get("X-RateLimit-Reset") or 0)
        except ValueError:
            reset = 0
        if reset > 1e12:  # milliseconds
            reset /= 1000
        wait = reset - time.time() if reset else 10
        self.sleep(max(1.0, min(MAX_WAIT, wait)))

    def page(self, category: str | None = None, page: int = 1) -> list[dict]:
        """One page (at most 10 startups, highest revenue first). Raises SourceError."""
        params = {"page": page, "limit": 10, "sort": "revenue-desc", **({"category": category} if category else {})}
        for attempt in range(2):
            delay = self._next - time.monotonic()
            if delay > 0:
                self.sleep(delay)
            self._next = time.monotonic() + self.interval
            try:
                resp = self.http.get(API, params=params)
            except httpx.HTTPError as exc:
                raise SourceError(f"network error: {exc}") from exc
            if resp.status_code == 429 and attempt == 0:
                self._wait_reset(resp.headers)
                continue
            if resp.status_code != 200:
                raise SourceError(f"TrustMRR answered HTTP {resp.status_code}", resp.status_code)
            if str(resp.headers.get("X-RateLimit-Remaining", "1")) == "0":
                self._wait_reset(resp.headers)  # used up this minute: wait before the next request
            return parse_startups(resp.json())
        raise SourceError("TrustMRR rate limit: gave up", 429)

    def collect(self, categories: list[str], cancel=None) -> list[dict]:
        """Page 1 of each category. Stops early (keeping what it has) when `cancel()` is true."""
        rows: list[dict] = []
        for cat in categories:
            if cancel and cancel():
                break
            rows.extend(self.page(cat))
        return rows
