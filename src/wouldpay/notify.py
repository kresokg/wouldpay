"""Desktop notifications (Ubuntu notify-send). Silently does nothing where it is not available."""

from __future__ import annotations

import shutil
import subprocess


def send(title: str, body: str) -> bool:
    """Show a desktop notification. Returns False (and does nothing) if notify-send is missing."""
    if not shutil.which("notify-send"):
        return False
    subprocess.run(["notify-send", "-a", "WouldPay", title, body[:400]], check=False)
    return True


def watch_summary(matches: dict[str, list]) -> tuple[str, str] | None:
    """(title, body) of a notification for new watch-word matches, or None if there are none."""
    if not matches:
        return None
    total = sum(len(v) for v in matches.values())
    lines = [f"“{w}”: {len(posts)} new · {posts[0].title[:70]}" for w, posts in matches.items()]
    return f"WouldPay: {total} new post(s) match your watch words", "\n".join(lines[:5])
