"""Money proof: evidence that people pay for this kind of product, labelled by how much it can be trusted.

Levels, strongest first (see docs/how-ranking-works.md):
  * verified       a similar startup's revenue, verified by TrustMRR from its payment provider (needs your key)
  * listed         a competitor's listed price (from Check competitors) or a paid App Store app
  * paid           someone posted a budget to get it built (Upwork job posts found through web search)
  * claimed        a founder's own post claiming revenue (What earns)
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from ..models import Idea, Post
from . import group as grouping

VERIFIED, LISTED, PAID, CLAIMED = "verified", "listed", "paid", "claimed"
LEVELS = (VERIFIED, LISTED, PAID, CLAIMED)
LEVEL_NAMES = {VERIFIED: "Verified", LISTED: "Listed price", PAID: "Paid to build", CLAIMED: "Claimed"}
# Points added to the idea's money points once per level found (the Money rating is then re-scaled).
WEIGHTS = {VERIFIED: 3.0, LISTED: 2.0, PAID: 1.5, CLAIMED: 1.0}
# TrustMRR categories -> our idea categories, to help matching
TRUSTMRR_CATS = {"marketing": "marketing", "social-media": "marketing", "sales": "sales", "ecommerce": "ecommerce",
                 "fintech": "finance", "developer-tools": "developer", "productivity": "automation",
                 "no-code": "automation", "customer-support": "operations"}


@dataclass
class Evidence:
    level: str
    label: str  # short text for the badge, e.g. "$12k MRR · Acme"
    url: str = ""
    monthly_usd: float | None = None

    def compact(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in ("", None)}


def _usd(v: float) -> str:
    if v >= 1_000_000:
        return f"${v / 1_000_000:.1f}M".replace(".0M", "M")
    if v >= 1000:
        return f"${v / 1000:.1f}k".replace(".0k", "k")
    return f"${v:,.0f}" if v >= 10 else f"${v:.2f}"


def _idea_tokens(idea: Idea) -> frozenset[str]:
    return grouping.tokens(" ".join(p.title for p in idea.posts[:5]))


# ---- verified (TrustMRR) ------------------------------------------------------
def verified(idea: Idea, startups: list[dict], limit: int = 2) -> list[Evidence]:
    """Startups that look like the same kind of product: 2 shared words, or 1 word plus a matching category."""
    toks = _idea_tokens(idea)
    if not toks or not startups:
        return []
    scored = []
    for s in startups:
        stoks = grouping.tokens(f"{s.get('name', '')} {s.get('description', '')}")
        shared = len(toks & stoks)
        cat = TRUSTMRR_CATS.get(s.get("category") or "") in idea.categories
        if shared >= 2 or (shared >= 1 and cat):
            scored.append((shared * 2 + cat, s))
    scored.sort(key=lambda x: (x[0], x[1].get("mrr") or 0), reverse=True)
    out, seen = [], set()
    for _, s in scored:
        if s["name"] in seen:
            continue
        seen.add(s["name"])
        money = s.get("mrr") or s.get("revenue_30d")
        if not money:
            continue
        kind = "MRR" if s.get("mrr") else "revenue last 30 days"
        out.append(Evidence(VERIFIED, f"{_usd(money)} {kind} · {s['name']}", s.get("website") or "", money))
        if len(out) >= limit:
            break
    return out


# ---- listed prices (Check competitors) ------------------------------------------
def listed(result: dict | None, limit: int = 3) -> list[Evidence]:
    """Prices from a saved competitor check: price hints of products, then paid App Store apps."""
    if not result:
        return []
    out = []
    for c in result.get("competitors") or []:
        prices = [p for p in c.get("prices") or [] if "$" in p]
        if c.get("kind") == "product" and prices:
            out.append(Evidence(LISTED, f"{prices[0]} · {c.get('name', '')}", c.get("url", "")))
    for a in result.get("apps") or []:
        if (a.get("price") or 0) > 0:
            out.append(Evidence(LISTED, f"{a.get('price_text') or _usd(a['price'])} app · {a.get('name', '')}",
                                a.get("url", "")))
    return out[:limit]


# ---- paid to build (Upwork job posts) ---------------------------------------------
_N = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)"
HOURLY = [re.compile(r"hourly[^$\n]{0,30}\$\s?" + _N + r"\s*(?:-|–|to)\s*\$\s?" + _N, re.I),
          re.compile(r"\$\s?" + _N + r"\s*(?:-|–|to)\s*\$\s?" + _N + r"\s*(?:/\s?h(?:ou)?r|per hour|an hour|hourly)", re.I)]
FIXED = re.compile(r"(?:est\.?\s*budget|budget|fixed[- ]price)[^$\n]{0,40}\$\s?" + _N + r"\s*(k\b)?", re.I)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def budget(text: str) -> str | None:
    """A budget from a job post: "$15–40/hour" or "$500 fixed", or None."""
    for rx in HOURLY:
        m = rx.search(text or "")
        if m:
            lo, hi = _num(m.group(1)), _num(m.group(2))
            if 0 < lo <= hi <= 500:
                return f"${lo:g}–{hi:g}/hour"
    m = FIXED.search(text or "")
    if m:
        v = _num(m.group(1)) * (1000 if m.group(2) else 1)
        if 5 <= v <= 1_000_000:
            return f"{_usd(v)} fixed"
    return None


def is_upwork(p: Post) -> bool:
    return "upwork.com" in (p.url or "")


def paid(idea: Idea, jobs: list[Post], limit: int = 2) -> list[Evidence]:
    """Budgets from the idea's own Upwork posts, then from Upwork job posts sharing 2+ words with it."""
    out = []
    own = [p for p in idea.posts if is_upwork(p)]
    toks = _idea_tokens(idea)
    others = [p for p in jobs if is_upwork(p) and p.uid not in {x.uid for x in idea.posts}
              and len(toks & grouping.tokens(p.title + " " + (p.text or "")[:300])) >= 2]
    for p in own + others:
        b = budget(p.title + "\n" + (p.text or ""))
        if b:
            out.append(Evidence(PAID, f"{b} · {p.title[:60]}", p.url))
            if len(out) >= limit:
                break
    return out


# ---- claimed (What earns) -----------------------------------------------------
def claimed(idea: Idea, limit: int = 2) -> list[Evidence]:
    return [Evidence(CLAIMED, f"{pr.claim} · {pr.post.title[:60]}", pr.post.url, pr.monthly_usd)
            for pr in idea.proof[:limit]]


def collect(idea: Idea, startups: list[dict], competitors: dict | None, jobs: list[Post]) -> list[Evidence]:
    """All money evidence for one idea, strongest level first."""
    return [*verified(idea, startups), *listed(competitors), *paid(idea, jobs), *claimed(idea)]


def boost(evidence: list[Evidence]) -> float:
    """Money points added: each level found counts once (Verified most, Claimed least)."""
    return sum(WEIGHTS[lv] for lv in {e.level for e in evidence})
