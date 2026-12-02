"""Shared HTTP client with a polite per-host rate limit."""

from __future__ import annotations

import html
import re
import threading
import time
from typing import Any

import httpx

from .. import __version__

USER_AGENT = f"linux:wouldpay:{__version__} (personal research tool; read-only)"


class SourceError(Exception):
    """Raised when a source cannot be reached or refuses us."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class PoliteClient:
    """HTTP client that waits at least `interval` seconds between requests (shared across threads).

    Keeps each source within its site's rate limits without every source doing its own timing.
    """

    def __init__(self, interval: float, timeout: float = 30.0, client: httpx.Client | None = None):
        self.interval = interval
        self._last = 0.0
        self._lock = threading.Lock()
        self.client = client or httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=timeout,
            follow_redirects=True,
        )

    def _wait(self) -> None:
        with self._lock:
            delay = self._last + self.interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()

    def get(self, url: str, params: dict[str, Any] | None = None, retries: int = 1) -> httpx.Response:
        """GET with the rate limit applied. Retries once on network errors, 429 (honouring Retry-After,
        at most 20 s) and 5xx. Raises SourceError for any other non-200 answer or when retries run out.
        """
        for attempt in range(retries + 1):
            self._wait()
            try:
                resp = self.client.get(url, params=params)
            except httpx.HTTPError as exc:
                if attempt == retries:
                    raise SourceError(f"network error: {exc}") from exc
                continue
            if resp.status_code == 429 and attempt < retries:
                try:
                    wait = float(resp.headers.get("Retry-After", "10") or 10)
                except ValueError:
                    wait = 10.0
                time.sleep(min(wait, 20))
                continue
            if resp.status_code >= 500 and attempt < retries:
                time.sleep(5)
                continue
            if resp.status_code != 200:
                raise SourceError(f"HTTP {resp.status_code} for {resp.url}", resp.status_code)
            return resp
        raise SourceError("gave up after retries")


_TAG = re.compile(r"<[^>]+>")


def clean_html(text: str | None) -> str:
    if not text:
        return ""
    text = re.sub(r"<(br|p|/p|li)\s*/?>", "\n", text, flags=re.I)
    text = _TAG.sub("", text)
    return html.unescape(text).strip()
