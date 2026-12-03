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
# Words just before an amount that say it is a price someone pays, not money someone earns:
# "too expensive at $300/month", "we pay $49 per month for Zapier", "it costs $20/mo".
PRICE_CUE = re.compile(
    r"\b(pay|pays|paying|paid|spend|spends|spending|spent|cost|costs|costing|price|priced|pricing|charge|charges|"
    r"charging|charged|fee|fees|bill|billed|billing|expensive|pricey|overpriced|cheap|cheaper|afford|budget|"
    r"subscription|subscribe|plan|tier|upgrade|license|for only|for just|starts at|starting at)\b",
    re.I,
)
# Words that say the amount is earned. When both kinds appear, the one closest to the amount wins.
EARN_CUE = re.compile(
    r"\b(make|makes|making|made|earn|earns|earning|earned|generate|generates|generating|generated|bring in|brings in|"
    r"bringing in|brought in|hit|hits|hitting|reached|reach|crossed|cross|grew|grow|growing|revenue|mrr|arr|"
    r"profit|profitable|sales|income|now at|we're at|we are at|i'm at|i am at)\b",
    re.I,
)
# Words just after an amount that say it is a price: "$29/month plan", "$10 per month per seat".
PRICE_AFTER = re.compile(r"\s*(?:for (?:the |a |an |our |their )?(?:\w+ )?)?(plan|tier|subscription|per (?:user|seat|license))\b",
                         re.I)
# A buyer talking about what they pay or would pay ("too expensive", "we pay", "I'd pay").
BUYER_VOICE = re.compile(r"\b(too expensive|overpriced|too pricey|we pay|i pay|we're paying|i'm paying|paying for)\b", re.I)
# Units that always mean earned money, whatever words are around them.
EARNED_UNITS = re.compile(r"mrr|arr|revenue|sales|profit", re.I)


def _is_price(text: str, m: re.Match) -> bool:
    """True if a "$X a month" match reads as a price someone pays, not money someone earns.

    Looks at the words between the start of the sentence and the amount (up to 60 letters), and just after it.
    """
    before = text[max(0, m.start() - 60):m.start()]
    before = re.split(r"[.!?\n;]", before)[-1]
    cues = [(c.end(), "price") for c in PRICE_CUE.finditer(before)] + \
           [(c.end(), "earn") for c in EARN_CUE.finditer(before)]
    if cues and max(cues)[1] == "price":
        return True
    return not cues and bool(PRICE_AFTER.match(text, m.end()))


def _revenue_after(text: str) -> re.Match | None:
    """The first "$X MRR" / "$X a month" style amount that is earned money, skipping prices and cost complaints."""
    for m in REVENUE_AFTER.finditer(text):
        if EARNED_UNITS.fullmatch(m.group(3).split()[-1]) or not _is_price(text, m):
            return m
    return None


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
    m = _revenue_after(text)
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
    if c and not claim and (sig.pay_intent or BUYER_VOICE.search(text)):
        c = None  # "my agency with 14 clients ... too expensive": a buyer describing themselves, not a founder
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
