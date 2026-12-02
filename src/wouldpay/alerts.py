"""After a refresh: desktop alerts when an idea newly turns Growing or gets new money proof.

What was already announced is remembered in the store (table `announced`), so nothing is repeated. The very first
time, everything already there is only remembered (no flood of old news). Switch off with `growing_alerts = false`.
"""

from __future__ import annotations

from .config import Settings
from .models import Idea
from .store import Store

BASELINE_KEY = "alerts:baseline"


def new_alerts(store: Store, ideas: list[Idea]) -> list[dict]:
    """Ideas that newly turned Growing or have money proof not announced before. Marks them as announced."""
    seen = store.announced_keys()
    first_time = not store.fresh(BASELINE_KEY, 24 * 365 * 100)
    out, new_keys = [], []
    for i in ideas:
        if i.trend == "Growing" and (i.id, "growing") not in seen:
            new_keys.append((i.id, "growing"))
            out.append({"idea_id": i.id, "kind": "growing", "text": f"📈 Growing: {i.label[:80]}"})
        for m in i.my_matches:
            key = f"mine:{m['id']}"
            if (i.id, key) not in seen:
                new_keys.append((i.id, key))
                out.append({"idea_id": i.id, "kind": "mine", "text": f"💡 Matches your idea “{m['text'][:40]}”: "
                                                                       f"{i.label[:50]}"})
        for e in i.money_proof:
            key = f"money:{e.level}:{e.label[:80]}"
            if (i.id, key) not in seen:
                new_keys.append((i.id, key))
                out.append({"idea_id": i.id, "kind": "money", "text": f"$ {e.level}: {e.label[:60]} · {i.label[:50]}"})
    store.mark_announced(new_keys)
    if first_time:
        store.log_fetch(BASELINE_KEY, True)
        return []  # first run: remember what is already there, announce only what comes later
    return out


def notify_alerts(alerts: list[dict]) -> bool:
    """One desktop notification for a refresh's alerts (False when there are none or notify-send is missing)."""
    from . import notify

    if not alerts:
        return False
    growing = sum(a["kind"] == "growing" for a in alerts)
    money = sum(a["kind"] == "money" for a in alerts)
    others = len(alerts) - growing - money
    parts = [f"{growing} idea(s) growing" if growing else "", f"{money} new money proof" if money else "",
             f"{others} other update(s)" if others else ""]
    title = "WouldPay: " + ", ".join(p for p in parts if p)
    return notify.send(title, "\n".join(a["text"] for a in alerts[:6]))


def after_refresh(settings: Settings, store: Store, ideas: list[Idea], extra: list[dict] | None = None) -> list[dict]:
    """Collect this refresh's alerts (plus `extra`, e.g. new competitors of starred ideas) and notify."""
    alerts = new_alerts(store, ideas) + list(extra or [])
    if settings.growing_alerts:
        notify_alerts(alerts)
    return alerts


# ---- watch starred ideas ------------------------------------------------------------
WATCH_KEY = "watch:starred"
WATCH_EVERY_HOURS = 30 * 24  # once a month


def watch_starred(settings: Settings, store: Store, ideas: list[Idea], web=None, apps=None, cancel=None,
                  now: float | None = None) -> list[dict]:
    """Once a month, re-run Check competitors for starred ideas (at most `settings.watch_starred`, the ones checked
    longest ago first) and flag competitors that are new since the last check. Returns alerts for those."""
    from . import pipeline, validate

    if settings.watch_starred <= 0 or store.fresh(WATCH_KEY, WATCH_EVERY_HOURS):
        return []
    starred = [i for sid in store.starred_ids() if (i := pipeline.find_idea(ideas, sid)) is not None]
    starred = list({i.id: i for i in starred}.values())
    if not starred:
        return []
    starred.sort(key=lambda i: (validate.cached(store, i.id) or {}).get("checked_at", 0))
    out = []
    for idea in starred[: settings.watch_starred]:
        if cancel and cancel():
            return out  # not marked as done: the rest is checked next time
        prev = validate.cached(store, idea.id)
        res = validate.check_competitors(idea, settings, store, refresh=True, web=web, apps=apps)
        if prev:
            old = {c.get("domain") for c in prev.get("competitors") or []} | {a.get("name") for a in prev.get("apps") or []}
            new = [c["name"] for c in res.get("competitors") or [] if c.get("domain") not in old]
            new += [a["name"] for a in res.get("apps") or [] if a.get("name") not in old]
            res["new_since_last"] = new
            res["previous_check"] = prev.get("checked_at")
            store.save_analysis(idea.id, validate.KIND, "watch", __import__("json").dumps(res, ensure_ascii=False))
            if new:
                out.append({"idea_id": idea.id, "kind": "competitors",
                            "text": f"🏁 {len(new)} new competitor(s) for ★ {idea.label[:50]}: {', '.join(new[:3])}"})
    store.log_fetch(WATCH_KEY, True)
    return out
