"""Apple App Store reviews: low-star reviews of popular business apps (Apple's public search and review feeds).

Finds apps with the free iTunes Search API, then reads each app's public customer-review feed. Only 1 to 3 star
reviews are kept: they are full of "I wish it could…". Reviewer names are never stored.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

from ..models import Post
from .base import PoliteClient

SEARCH = "https://itunes.apple.com/search"
# Apple's review feed is patchy: for a given app one URL style can return 50 reviews while another returns none.
# We try each style in turn and stop at the first that has reviews.
REVIEW_URLS = (
    "https://itunes.apple.com/{country}/rss/customerreviews/page=1/id={app_id}/sortby=mostrecent/json",
    "https://itunes.apple.com/{country}/rss/customerreviews/id={app_id}/json",
    "https://itunes.apple.com/{country}/rss/customerreviews/page=1/id={app_id}/sortby=mostrecent/xml",
)
_ATOM = "{http://www.w3.org/2005/Atom}"
_IM = "{http://itunes.apple.com/rss}"


def _label(entry: dict, key: str) -> str:
    v = entry.get(key)
    if isinstance(v, dict):
        return str(v.get("label", ""))
    return ""


def _ts(value: str) -> float:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (ValueError, AttributeError):
        return 0.0


def parse_search(payload: dict[str, Any]) -> list[tuple[int, str]]:
    return [(int(a["trackId"]), str(a.get("trackName", "")))
            for a in payload.get("results", []) if a.get("trackId")]


def xml_to_payload(xml_text: str) -> dict[str, Any]:
    """Turn the XML review feed into the same shape as the JSON one, so one parser handles both."""
    root = ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text)
    entries = []
    for e in root.findall(f"{_ATOM}entry"):
        content = ""
        for c in e.findall(f"{_ATOM}content"):
            if c.get("type", "text") == "text":
                content = c.text or ""
                break
        entries.append({
            "id": {"label": e.findtext(f"{_ATOM}id") or ""},
            "title": {"label": e.findtext(f"{_ATOM}title") or ""},
            "content": {"label": content},
            "updated": {"label": e.findtext(f"{_ATOM}updated") or ""},
            "im:rating": {"label": e.findtext(f"{_IM}rating") or ""},
            "im:voteSum": {"label": e.findtext(f"{_IM}voteSum") or "0"},
        })
    return {"feed": {"entry": entries}}


def parse_reviews(payload: dict[str, Any], app_id: int, app_name: str, max_rating: int = 3) -> list[Post]:
    entries = payload.get("feed", {}).get("entry", [])
    if isinstance(entries, dict):
        entries = [entries]
    out: list[Post] = []
    for e in entries:
        rating = _label(e, "im:rating")
        if not rating.isdigit():
            continue  # the first entry can describe the app itself
        if int(rating) > max_rating:
            continue
        rid = _label(e, "id")
        votes = _label(e, "im:voteSum")
        out.append(Post(
            uid=f"appstore:{app_id}:{rid}",
            source="appstore",
            community=f"App Store: {app_name[:40]}",
            title=f"{_label(e, 'title')} ({rating}★ review of {app_name[:40]})",
            text=_label(e, "content")[:3000],
            score=int(votes) if votes.lstrip("-").isdigit() and int(votes) > 0 else 0,
            num_comments=0,
            created_utc=_ts(_label(e, "updated")),
            url=f"https://apps.apple.com/app/id{app_id}",
            tags=f"rating:{rating}",
        ))
    return out


class AppStoreSource:
    def __init__(self, interval: float = 3.0, client: PoliteClient | None = None, country: str = "us"):
        self.http = client or PoliteClient(interval)
        self.country = country

    def find_apps(self, term: str, limit: int = 3) -> list[tuple[int, str]]:
        """Top `limit` App Store apps for a search term, as (app id, name). Raises SourceError on HTTP errors."""
        params = {"term": term, "entity": "software", "limit": limit, "country": self.country}
        return parse_search(self.http.get(SEARCH, params).json())

    def search_apps(self, term: str, limit: int = 10) -> list[dict[str, Any]]:
        """Apple's plain search answer (name, price, rating counts…) for the competitor check."""
        params = {"term": term, "entity": "software", "limit": limit, "country": self.country}
        return list(self.http.get(SEARCH, params).json().get("results", []))

    def reviews(self, app_id: int, app_name: str) -> list[Post]:
        """Recent 1 to 3 star reviews of one app (Apple's feed gives about the latest 50).

        Tries each feed URL style in turn; returns [] instead of raising when none of them has reviews.
        """
        for pattern in REVIEW_URLS:
            url = pattern.format(country=self.country, app_id=app_id)
            try:
                resp = self.http.get(url)
                payload = xml_to_payload(resp.text) if url.endswith("/xml") else resp.json()
            except Exception:  # noqa: BLE001 - a bad page from Apple just means "try the next style"
                continue
            entries = payload.get("feed", {}).get("entry") or []
            if entries:
                return parse_reviews(payload, app_id, app_name)
        return []  # Apple returned nothing for this app right now; not an error

    def search_reviews(self, term: str, apps: int = 3) -> list[Post]:
        """Low-star reviews for the top `apps` apps found for `term`. Fails only if the app search itself fails."""
        posts: list[Post] = []
        for app_id, name in self.find_apps(term, apps):
            posts.extend(self.reviews(app_id, name))
        return posts
