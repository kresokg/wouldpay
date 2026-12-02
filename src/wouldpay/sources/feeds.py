"""Any RSS or Atom feed (forums, blogs, newsletters, Indie Hackers-style sites that publish feeds)."""

from __future__ import annotations

import hashlib
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime

from ..models import Post
from .base import PoliteClient, clean_html

ATOM = "{http://www.w3.org/2005/Atom}"


def _uid(link: str, title: str) -> str:
    return "feed:" + hashlib.sha1((link or title).encode()).hexdigest()[:16]


def _date(value: str | None) -> float:
    if not value:
        return time.time()
    try:
        return parsedate_to_datetime(value).timestamp()
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return time.time()


def _strip_author(text: str) -> str:
    return re.sub(r"submitted by\s+/?u/\S+.*$", "", text, flags=re.S).strip()


def parse_feed(xml_text: str, fallback_name: str = "Feed") -> list[Post]:
    """Posts from an RSS or Atom document. Feeds have no votes, so score is 0 (RSS comment counts are kept).

    Raises xml.etree.ElementTree.ParseError if the text is not XML.
    """
    root = ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text)
    out: list[Post] = []
    if root.tag == f"{ATOM}feed":
        name = (root.findtext(f"{ATOM}title") or fallback_name).strip()
        for e in root.findall(f"{ATOM}entry"):
            link_el = e.find(f"{ATOM}link")
            link = link_el.get("href", "") if link_el is not None else ""
            title = (e.findtext(f"{ATOM}title") or "").strip()
            body = clean_html(e.findtext(f"{ATOM}content") or e.findtext(f"{ATOM}summary"))
            out.append(Post(uid=_uid(link, title), source="feed", community=name[:40], title=title,
                            text=_strip_author(body)[:4000], score=0, num_comments=0,
                            created_utc=_date(e.findtext(f"{ATOM}published") or e.findtext(f"{ATOM}updated")), url=link))
        return out
    channel = root.find("channel")
    if channel is None:
        return out
    name = (channel.findtext("title") or fallback_name).strip()
    for it in channel.findall("item"):
        link = (it.findtext("link") or "").strip()
        title = (it.findtext("title") or "").strip()
        body = clean_html(it.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or it.findtext("description"))
        comments = it.findtext("{http://purl.org/rss/1.0/modules/slash/}comments")
        out.append(Post(uid=_uid(link, title), source="feed", community=name[:40], title=title,
                        text=_strip_author(body)[:4000], score=0, num_comments=int(comments) if comments and comments.isdigit() else 0,
                        created_utc=_date(it.findtext("pubDate")), url=link))
    return out


class FeedSource:
    def __init__(self, interval: float = 2.0, client: PoliteClient | None = None):
        self.http = client or PoliteClient(interval)

    def fetch(self, url: str, label: str | None = None) -> list[Post]:
        """Read one feed URL. `label` replaces the feed's own title as the community name.

        Raises SourceError on HTTP errors and ParseError if the page is not a valid feed.
        """
        posts = parse_feed(self.http.get(url).text, fallback_name=re.sub(r"^https?://(www\.)?([^/]+).*$", r"\2", url))
        if label:
            for p in posts:
                p.community = label
        return posts
