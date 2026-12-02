"""Trends: is an idea talked about more, about the same, or less than before?

Counts how many of an idea's posts were written in each of the last 8 weeks (from each post's own date) and
labels the idea Growing, Steady or Fading. Posts without a real date (some web search results) are left out.

The refresh also saves a small snapshot of posts per idea per day (store table `idea_days`), so an idea keeps
its history after its older posts fall outside the "last N days" window.
"""

from __future__ import annotations

import time

from ..models import Post

WEEKS = 8
DAY = 86400
WEEK = 7 * DAY
MIN_POSTS = 3  # fewer dated posts than this in the weeks compared: no label (too little to call a trend)
GROWING, STEADY, FADING = "Growing", "Steady", "Fading"
LABELS = (GROWING, STEADY, FADING)


def has_date(p: Post) -> bool:
    return "date:unknown" not in (p.tags or "") and bool(p.created_utc)


def day_key(ts: float) -> str:
    """UTC calendar day, e.g. "2026-12-02"."""
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def _day_ts(day: str) -> float:
    """Noon UTC of a day key, so it falls clearly inside one week bucket."""
    import calendar

    return calendar.timegm(time.strptime(day, "%Y-%m-%d")) + DAY / 2


def daily_counts(posts: list[Post], now: float | None = None) -> dict[str, int]:
    """Dated posts per UTC day over the last 8 weeks (only days with posts)."""
    now = now or time.time()
    out: dict[str, int] = {}
    for p in posts:
        if has_date(p) and 0 <= now - p.created_utc < WEEKS * WEEK:
            k = day_key(p.created_utc)
            out[k] = out.get(k, 0) + 1
    return out


def weekly_counts(posts: list[Post], now: float | None = None, history: dict[str, int] | None = None) -> list[int]:
    """Posts per week for the last 8 weeks, oldest first (the last number is the most recent 7 days).

    `history` maps day -> saved post count from earlier refreshes. For each day the larger of the saved and the
    live count is used, so posts that dropped out of the time window still count.
    """
    now = now or time.time()
    days = daily_counts(posts, now)
    for day, n in (history or {}).items():
        days[day] = max(days.get(day, 0), n)
    weeks = [0] * WEEKS
    for day, n in days.items():
        age = now - _day_ts(day)
        if -DAY < age < WEEKS * WEEK:
            idx = WEEKS - 1 - min(WEEKS - 1, max(0, int(age // WEEK)))
            weeks[idx] += n
    return weeks


def label(weeks: list[int]) -> str:
    """Growing / Steady / Fading from 8 weekly counts (oldest first), or "" when there are too few posts.

    The rule (documented in docs/how-ranking-works.md): compare the last 2 weeks with the 4 weeks before, per week.
      * Growing: at least 3 posts in the last 2 weeks, and their weekly rate is at least 1.5x the rate before.
      * Fading:  at least 3 posts in the 4 weeks before, and the recent weekly rate is at most half of that.
      * Steady:  at least 3 posts in those 6 weeks, and neither of the above.
    """
    if len(weeks) < 6:
        return ""
    recent = sum(weeks[-2:])
    before = sum(weeks[-6:-2])
    recent_rate, before_rate = recent / 2, before / 4
    if recent >= MIN_POSTS and recent_rate >= 1.5 * before_rate:
        return GROWING
    if before >= MIN_POSTS and recent_rate <= 0.5 * before_rate:
        return FADING
    if recent + before >= MIN_POSTS:
        return STEADY
    return ""


def growth(weeks: list[int]) -> float:
    """How much faster the last 2 weeks are than the 4 before (sort key for "Growing")."""
    if len(weeks) < 6:
        return 0.0
    return sum(weeks[-2:]) / 2 - sum(weeks[-6:-2]) / 4


def sparkline_svg(weeks: list[int], width: int = 64, height: int = 18, color: str = "currentColor") -> str:
    """A tiny line chart of the weekly counts as inline SVG (no JavaScript, no chart library)."""
    if not weeks:
        return ""
    top = max(weeks) or 1
    step = (width - 4) / max(1, len(weeks) - 1)
    pts = " ".join(f"{2 + i * step:.1f},{height - 2 - (v / top) * (height - 4):.1f}" for i, v in enumerate(weeks))
    last_x, last_y = pts.split(" ")[-1].split(",")
    return (f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="posts per week: {", ".join(map(str, weeks))}">'
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6" stroke-linejoin="round" '
            f'stroke-linecap="round"/><circle cx="{last_x}" cy="{last_y}" r="1.8" fill="{color}"/></svg>')
