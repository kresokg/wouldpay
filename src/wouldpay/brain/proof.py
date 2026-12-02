"""Proof mode: find posts where founders share (claimed) revenue or customers."""

from __future__ import annotations

import re

from ..models import Post, ProofPost
from . import signals

_NUM = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
REVENUE_AFTER = re.compile(
    r"\$\s?" + _NUM + r"\s?(k|m)?\s*"
    r"(mrr|arr|/\s?mo(?:nth)?\b|per month|a month|monthly|/\s?yr\b|/\s?year|per year|a year|annual|"
    r"in (?:monthly )?revenue|revenue|in sales|in profit|profit)",
    re.I,
)
REVENUE_BEFORE = re.compile(r"\b(mrr|arr|revenue)\s*(?:of|is|at|hit|reached|crossed|:|=)?\s*\$\s?" + _NUM + r"\s?(k|m)?", re.I)
CUSTOMERS = re.compile(r"\b" + _NUM + r"\s?(k)?\+?\s+(paying\s+)?(customers|subscribers|clients|paid users)\b", re.I)
SOLD = re.compile(r"\b(sold|acquired|exited)\b.{0,30}\b(my|our|the)\s+(saas|app|startup|business|company|side ?project|product)\b"
                  r"|\b(my|our)\s+(saas|app|startup|side ?project)\b.{0,20}\b(got acquired|was acquired|sold)\b", re.I)


def _amount(num: str, mult: str | None) -> float:
    value = float(num.replace(",", ""))
    if mult:
        value *= 1000 if mult.lower() == "k" else 1_000_000
    return value


def _fmt(v: float) -> str:
    if v >= 1_000_000:
        return f"${v / 1_000_000:.1f}M".replace(".0M", "M")
    if v >= 1000:
        return f"${v / 1000:.1f}k".replace(".0k", "k")
    return f"${v:.0f}"


FOUNDER_VOICE = re.compile(
    r"\b(my|our) (saas|app|product|startup|tool|side ?project|extension|business|company)\b|\bwe (hit|reached|crossed|are at|'re at|made|grew|built|launched)\b"
    r"|\bi (hit|reached|crossed|made|grew|built|launched|sold)\b|\b(hit|reached|crossed|at) \$|\bso far\b|\bmrr\b|\barr\b|\bgot acquired\b|\bsold\b",
    re.I,
)


def extract(post: Post) -> ProofPost | None:
    """Pull a revenue, customer or "sold it" claim out of a post, or None if there is none.

    Only founder-voice posts about software count; questions asking for a tool are skipped.
    Yearly figures are turned into monthly, and amounts under $10 or over $5M a month are dropped as noise.
    """
    text = post.full_text
    sig = signals.detect(text)
    if not sig.is_software:
        return None
    if not FOUNDER_VOICE.search(text):
        return None
    if post.kind == "post" and (any(pat.search(post.title) for pat in signals.PAIN[:3])
                                or ("?" in post.title and "mrr" not in post.title.lower())):
        return None  # a question asking for a tool is not a revenue story
    monthly: float | None = None
    claim = ""
    m = REVENUE_AFTER.search(text)
    if m:
        value = _amount(m.group(1), m.group(2))
        unit = m.group(3).lower()
        if unit == "arr" or "yr" in unit or "year" in unit or "annual" in unit:
            monthly = value / 12
            claim = f"{_fmt(value)} ARR"
        elif unit == "mrr" or "mo" in unit or "month" in unit:
            monthly = value
            claim = f"{_fmt(value)} MRR"
        else:
            claim = f"{_fmt(value)} revenue"
    else:
        m = REVENUE_BEFORE.search(text)
        if m:
            value = _amount(m.group(2), m.group(3))
            unit = m.group(1).lower()
            if unit == "arr":
                monthly, claim = value / 12, f"{_fmt(value)} ARR"
            elif unit == "mrr":
                monthly, claim = value, f"{_fmt(value)} MRR"
            else:
                claim = f"{_fmt(value)} revenue"
    customers = None
    c = CUSTOMERS.search(text)
    if c:
        customers = int(_amount(c.group(1), c.group(2)))
        if not claim:
            claim = f"{customers:,} {'paying ' if c.group(3) else ''}{c.group(4).lower()}"
    sold = bool(SOLD.search(text))
    if sold and not claim:
        claim = "sold the product"
    if not claim:
        return None
    # Ignore absurd or tiny numbers that are usually not revenue claims.
    if monthly is not None and (monthly < 10 or monthly > 5_000_000):
        return None
    return ProofPost(post=post, claim=claim, monthly_usd=round(monthly, 2) if monthly else None,
                     customers=customers, sold=sold, categories=sig.categories)


def rank(proofs: list[ProofPost]) -> list[ProofPost]:
    """Strongest claims first: monthly revenue, then customer count, then votes plus comments."""
    def key(p: ProofPost) -> tuple:
        return (p.monthly_usd or 0, p.customers or 0, p.post.score + p.post.num_comments)
    return sorted(proofs, key=key, reverse=True)


def _story_key(p: ProofPost) -> str:
    name = p.post.title if p.post.kind == "post" else p.post.text
    words = re.findall(r"[a-z0-9]+", name.lower())
    return " ".join(words[:12]) if len(words) >= 4 else ""


def dedupe(proofs: list[ProofPost]) -> list[ProofPost]:
    """Fold cross-posts of the same story (same opening words) into the best-ranked copy.

    Expects ranked input, so the copy that is kept is the one with the strongest claim.
    """
    out: list[ProofPost] = []
    seen: dict[str, ProofPost] = {}
    for p in proofs:
        key = _story_key(p)
        if key and key in seen:
            seen[key].duplicates.append(p.post)
            continue
        if key:
            seen[key] = p
        out.append(p)
    return out
