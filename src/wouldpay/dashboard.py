"""Branch dashboard: business branches side by side, and the pain map (which jobs a branch's ideas are about)."""

from __future__ import annotations

import re
from functools import lru_cache

from .brain.money import WEIGHTS
from .config import BRANCH_JOBS, PAIN_JOBS
from .models import Idea

OTHER = "Other"


@lru_cache(maxsize=32)
def _job_rules(branch: str) -> tuple[tuple[str, re.Pattern], ...]:
    rules = []
    extra = BRANCH_JOBS.get(branch, {})
    for job, words in PAIN_JOBS.items():
        ws = sorted({*words, *extra.get(job, [])}, key=len, reverse=True)
        rules.append((job, re.compile(r"(?<![\w-])(" + "|".join(re.escape(w) for w in ws) + r")(?![\w-])", re.I)))
    return tuple(rules)


def job_of(idea: Idea, branch: str = "") -> str:
    """The job an idea is about (first matching rule, else "Other"), from its titles and the start of its posts."""
    text = " ".join(p.title + " " + (p.text or "")[:400] for p in idea.posts[:4])
    for job, rx in _job_rules(branch):
        if rx.search(text):
            return job
    return OTHER


def pain_map(ideas: list[Idea], branch: str) -> list[dict]:
    """[{job, ideas, examples}] for one branch's ideas, biggest first, "Other" last."""
    buckets: dict[str, list[Idea]] = {}
    for i in ideas:
        if branch in i.branches:
            buckets.setdefault(job_of(i, branch), []).append(i)
    rows = [{"job": job, "ideas": len(v), "examples": [i.label[:80] for i in v[:3]]} for job, v in buckets.items()]
    return sorted(rows, key=lambda r: (r["job"] == OTHER, -r["ideas"]))


def money_strength(idea: Idea) -> float:
    """0 (no money proof) to 3 (verified): the weight of the strongest level found."""
    return max((WEIGHTS[e.level] for e in idea.money_proof), default=0.0)


def branch_stats(ideas: list[Idea], packs: dict[str, dict], active: list[str] | None = None) -> list[dict]:
    """One row per branch that is on or has ideas: counts, money proof, competitors found, top 3 ideas, pain map."""
    out = []
    for pid, pack in packs.items():
        mine = [i for i in ideas if pid in i.branches]
        if not mine and pid not in (active or []):
            continue
        checked = [i for i in mine if i.market]
        levels = {lv: sum(1 for i in mine if any(e.level == lv for e in i.money_proof)) for lv in WEIGHTS}
        out.append({
            "id": pid, "label": pack["label"], "on": pid in (active or []), "ideas": len(mine),
            "growing": sum(1 for i in mine if i.trend == "Growing"),
            "sweet_spots": sum(1 for i in mine if i.market.get("sweet_spot")),
            "money_levels": levels,
            "money_strength": round(sum(money_strength(i) for i in mine) / len(mine), 2) if mine else 0.0,
            "checked": len(checked),
            "avg_competitors": round(sum(i.market.get("found", 0) for i in checked) / len(checked), 1) if checked else None,
            "top": [{"id": i.id, "label": i.label, "score": round(i.total)} for i in sorted(mine, key=lambda i: i.total,
                                                                                           reverse=True)[:3]],
            "pain_map": pain_map(mine, pid),
        })
    return sorted(out, key=lambda r: (-r["ideas"], r["label"]))
