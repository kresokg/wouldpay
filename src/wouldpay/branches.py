"""Business branches ("niche packs"): checking packs, their searches, the Brave cost and tagging ideas.

A pack is a small dict (see config.BRANCH_PACKS). Built-in packs live in config.py; your own packs are saved in
config.toml under [custom_branches.<id>] after you confirm them in Settings (the AI pack builder makes a draft).
"""

from __future__ import annotations

import re
from functools import lru_cache

from .config import (BRANCH_PACKS, BRAVE_FREE_SEARCHES, PACK_CACHE_HOURS, PACK_MAX_WEB, PACK_REDDIT_PHRASE,
                     Settings)
from .models import Idea

LIST_LIMITS = {  # key -> (min items, max items, max characters per item)
    "subreddits": (1, 4, 21),
    "web": (0, 2, 120),
    "se_phrases": (0, 2, 60),
    "hn_phrases": (0, 2, 60),
    "appstore_terms": (0, 3, 40),
    "keywords": (3, 25, 40),
}
ALLOWED_KEYS = {"label", "feeds", *LIST_LIMITS}
SUBREDDIT = re.compile(r"^[A-Za-z0-9_]{2,21}$")
WEEKS_PER_MONTH = 52 / 12
DAILY_REFRESHES_PER_MONTH = 30


class PackError(ValueError):
    """A pack that does not have the right shape. The message lists every problem found."""


def validate_pack(raw) -> dict:
    """A clean copy of a pack, or PackError. Strict: unknown keys, wrong types, too many or too long items and
    web addresses inside searches are all refused (a pack must stay small and cheap)."""
    problems: list[str] = []
    if not isinstance(raw, dict):
        raise PackError("A pack must be a JSON object.")
    unknown = sorted(set(raw) - ALLOWED_KEYS)
    if unknown:
        problems.append(f"unknown keys: {', '.join(unknown)}")
    label = raw.get("label")
    if not isinstance(label, str) or not 2 <= len(label.strip()) <= 50:
        problems.append("label must be text of 2 to 50 characters")
    out: dict = {"label": label.strip() if isinstance(label, str) else ""}
    for key, (lo, hi, max_len) in LIST_LIMITS.items():
        items = raw.get(key, [])
        if not isinstance(items, list) or not all(isinstance(x, str) for x in items):
            problems.append(f"{key} must be a list of text")
            continue
        clean: list[str] = []
        for x in items:
            x = " ".join(x.split())
            if key == "subreddits":
                x = re.sub(r"^/?r/", "", x)
                if not SUBREDDIT.match(x):
                    problems.append(f"'{x[:30]}' is not a Reddit community name")
                    continue
            if not x or len(x) > max_len:
                problems.append(f"{key}: '{x[:30]}' is empty or longer than {max_len} characters")
                continue
            if re.search(r"https?://|www\.", x, re.I):
                problems.append(f"{key}: '{x[:30]}' must not contain a web address")
                continue
            if key == "keywords" and len(x) < 2:
                problems.append(f"keyword '{x}' is shorter than 2 characters")
                continue
            if x.lower() not in [c.lower() for c in clean]:
                clean.append(x)
        if not lo <= len(clean) <= hi:
            problems.append(f"{key} needs {lo} to {hi} items (has {len(clean)})")
        out[key] = clean
    feeds = raw.get("feeds", [])
    clean_feeds = []
    if not isinstance(feeds, list) or len(feeds) > 3:
        problems.append("feeds must be a list of at most 3 [label, url] pairs")
    else:
        for f in feeds:
            if (not isinstance(f, (list, tuple)) or len(f) != 2 or not all(isinstance(x, str) for x in f)
                    or not re.match(r"^https://[^\s\"']{4,300}$", f[1])):
                problems.append("each feed must be [label, https URL]")
                continue
            clean_feeds.append([f[0].strip()[:60] or f[1], f[1]])
    out["feeds"] = clean_feeds
    if problems:
        raise PackError("; ".join(dict.fromkeys(problems)))
    return out


def slugify(name: str, taken: set[str] | None = None) -> str:
    """A pack id from its name, e.g. "Dog groomers" -> "dog-groomers" (never one already taken)."""
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "branch"
    taken = set(taken or ()) | set(BRANCH_PACKS)
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def web_queries(pack: dict) -> list[str]:
    """The pack's Brave searches: one per Reddit community (`site:reddit.com/r/X ...`), then its own, at most 6."""
    out = [f"site:reddit.com/r/{sub} {PACK_REDDIT_PHRASE}" for sub in pack.get("subreddits", [])[:4]]
    out += list(pack.get("web", []))
    return list(dict.fromkeys(out))[:PACK_MAX_WEB]


def brave_estimate(settings: Settings, packs: list[str] | None = None, presets: list[str] | None = None,
                   own: list[str] | None = None) -> dict:
    """Brave searches a month: ready-made and own searches with a daily refresh (only while the general branch is on; each runs once a day at most),
    plus switched-on packs (each search once a week). Pass `packs` / `presets` / `own` to estimate unsaved choices.

    Also counts the monthly competitor re-check of starred ideas (3 searches each, up to `watch_starred`).
    Returns {"per_refresh", "base", "packs": {id: searches}, "watch", "total", "free"}."""
    from dataclasses import replace

    s = replace(settings, branches=list(settings.branches if packs is None else packs),
                web_presets=list(settings.web_presets if presets is None else presets),
                web_queries=list(settings.web_queries if own is None else own))
    # The general web searches run with the general branch; your searches attached to a branch always run.
    base_q = s.web_query_list if s.general_on else [q for q in s.web_queries if s.branch_of(q)]
    per_pack: dict[str, int] = {}
    seen = set(base_q)
    for pid, pack in s.active_packs.items():
        qs = [q for q in web_queries(pack) if q not in seen]
        seen.update(qs)
        per_pack[pid] = round(len(qs) * WEEKS_PER_MONTH * 24 * 7 / PACK_CACHE_HOURS)
    base = len(base_q) * DAILY_REFRESHES_PER_MONTH
    watch = max(0, s.watch_starred) * 3  # monthly competitor re-check of starred ideas: 3 searches each
    return {"per_refresh": len(base_q), "base": base, "packs": per_pack, "watch": watch,
            "total": base + sum(per_pack.values()) + watch, "free": BRAVE_FREE_SEARCHES}


@lru_cache(maxsize=64)
def _keyword_rx(words: tuple[str, ...]) -> re.Pattern | None:
    words = tuple(w for w in words if w.strip())
    if not words:
        return None
    return re.compile(r"(?<![\w-])(" + "|".join(re.escape(w.strip()) for w in sorted(words, key=len, reverse=True))
                      + r")(?![\w-])", re.I)


def match_branches(text: str, communities: set[str], packs: dict[str, dict]) -> list[str]:
    """Pack ids whose keywords appear in `text` (whole words) or whose Reddit communities posted it."""
    out = []
    low_comms = {c.lower() for c in communities}
    for pid, pack in packs.items():
        subs = {f"r/{s}".lower() for s in pack.get("subreddits", [])}
        rx = _keyword_rx(tuple(pack.get("keywords", [])))
        if (subs & low_comms) or (rx is not None and rx.search(text)):
            out.append(pid)
    return out


def tag_ideas(ideas: list[Idea], packs: dict[str, dict]) -> None:
    """Set `idea.branches`: branches its posts were tagged with ("branch:<id>", from a pack's searches, your
    feeds, searches or imports), then branches whose keywords or communities match."""
    for idea in ideas:
        tagged = [t[7:] for p in idea.posts for t in (p.tags or "").split(",") if t.startswith("branch:")]
        text = " ".join(p.title + " " + (p.text or "")[:600] for p in idea.posts[:5])
        matched = match_branches(text, {p.community for p in idea.posts}, packs) if packs else []
        idea.branches = list(dict.fromkeys([*tagged, *matched]))
