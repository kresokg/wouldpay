"""Turn posts into ranked, judged ideas (rules layer)."""

from __future__ import annotations

import math
import re
import time
from collections import Counter
from dataclasses import dataclass

from ..config import Profile
from ..models import Idea, Post, ProofPost, Ratings
from . import group as grouping
from . import signals
from .signals import Signals


@dataclass
class ScoredPost:
    post: Post
    sig: Signals
    score: float
    reasons: list[str]


NEUTRAL_ENGAGEMENT = 1.5  # web results have no votes or comments; about a typical small post, not zero
UNKNOWN_DATE_RECENCY = 0.75  # recency for posts without a real date (middle of the 0.5..1.0 range)


def _no_date(p: Post) -> bool:
    return "date:unknown" in (p.tags or "")


def _engagement(p: Post) -> float:
    """Log-scaled votes and comments, so one viral post cannot drown out the rest.

    "Me too" comments weigh most: they are direct proof that others have the same problem.
    Web search results carry no votes or comments, so they get a neutral value instead of zero.
    """
    if p.source == "search" and not p.score and not p.num_comments and not p.metoo:
        return NEUTRAL_ENGAGEMENT
    return math.log1p(max(p.score, 0)) * 0.6 + math.log1p(p.num_comments) * 0.8 + 1.5 * math.log1p(p.metoo or 0)


def _recency(p: Post, now: float) -> float:
    """Multiplier from 1.0 (today) fading towards 0.5 over about a month; old posts still count, just less.
    Posts without a real date get a neutral 0.75."""
    if _no_date(p):
        return UNKNOWN_DATE_RECENCY
    age_days = max(0.0, (now - p.created_utc) / 86400)
    return 0.5 + 0.5 * math.exp(-age_days / 30)


def score_post(p: Post, now: float | None = None) -> ScoredPost | None:
    """Score one post. Returns None if it is not about a software-solvable problem.

    Money signals count double. Posts with no money signal keep only 30% of their score, and
    self-promotion loses 3 points, so plain complaints and launches sink below real buying intent.
    """
    now = now or time.time()
    text = p.full_text + ("\n" + p.comments_text if p.comments_text else "")
    sig = signals.detect(text)
    if not sig.is_software:
        return None
    reasons: list[str] = []
    if sig.pay_intent:
        reasons.append("says they'd pay")
    if sig.current_spend:
        reasons.append("already pays for something")
    if sig.loss:
        reasons.append("losing time or money")
    if sig.business:
        reasons.append("business problem")
    if sig.workaround and (sig.pain or sig.loss):
        reasons.append("uses a workaround today (" + ", ".join(dict.fromkeys(_nice(w) for w in sig.workaround[:3])) + ")")
    if p.metoo:
        reasons.append(f"{p.metoo} 'me too' comments")
    if sig.pain:
        reasons.append("asks for a tool / complains")
    base = sig.money_points * 2 + min(len(sig.pain), 3) + _engagement(p)
    if sig.workaround and (sig.pain or sig.loss):
        base += 2
    if sig.self_promo:
        base -= 3
    if not sig.has_money_signal:
        base *= 0.3
    total = max(0.0, base) * _recency(p, now)
    return ScoredPost(p, sig, total, reasons)


def _nice(w: str) -> str:
    return "copy-paste" if w.startswith("copy") else w


def _scale(value: float, steps: list[float]) -> int:
    """Map a number to 1..5 using 4 thresholds."""
    return 1 + sum(1 for s in steps if value >= s)


def _fit(text: str, sig: Signals, kind: str, profile: Profile) -> int:
    """How well an idea suits the user's profile (1-5), starting from 2.

    +1 for a matching interest, +1 for automation-type work when they know Python or automation,
    +1 when one of their skills is named, -1 for hard builds when they have under 15 hours a week.
    """
    t = text.lower()
    score = 2
    interests = [i.lower() for i in profile.interests]
    if any(i in t or i in sig.categories for i in interests):
        score += 1
    skills = " ".join(profile.skills).lower()
    if kind in ("workflow automation", "API", "mini app", "browser extension") and ("python" in skills or "automation" in skills):
        score += 1
    if sig.hard_build and profile.hours_per_week < 15:
        score -= 1
    if any(re.search(r"\b" + re.escape(s.lower()) + r"\b", t) for s in profile.skills):
        score += 1
    return max(1, min(5, score))


MONEY_STEPS = [2, 4, 6.5, 9]  # money points needed for a Money rating of 2, 3, 4 and 5
WEIGHTS = {"money": 0.30, "demand": 0.25, "gap": 0.15, "effort": 0.10, "reach": 0.10, "fit": 0.10}


def total_from(ratings: dict[str, int], red_flags: int = 0, has_money_signal: bool = True) -> float:
    """The 0-100 score from six 1-5 ratings. Used for both the rule ratings and the AI's ratings.

    Each red flag costs 6 points; with no money signal the score is cut to 60%.
    """
    total = sum(max(1, min(5, int(ratings.get(k, 1) or 1))) * w for k, w in WEIGHTS.items()) * 20
    total -= 6 * red_flags
    if not has_money_signal:
        total *= 0.6
    return max(0.0, min(100.0, total))


def build_ideas(posts: list[Post], profile: Profile, proofs: list[ProofPost] | None = None,
                now: float | None = None, penalties: dict[str, str] | None = None,
                watch_words: list[str] | None = None) -> list[Idea]:
    """Score, group and rate posts. `penalties` maps post uid -> reason for a lower score (noise filters).

    Revenue-story posts are left out (they live in What earns). A penalised post scores 60% before grouping,
    and an idea loses 20% per distinct penalty (at most two). "Rising" means 2+ posts this week, more than last week.
    """
    now = now or time.time()
    penalties = penalties or {}
    proof_ids = {uid for pr in proofs or [] for uid in pr.uids}
    scored = [sp for p in posts if p.uid not in proof_ids
              and (sp := score_post(p, now)) is not None and sp.score > 0]
    for sp in scored:
        if sp.post.uid in penalties:
            sp.score *= 0.6
    scored.sort(key=lambda s: s.score, reverse=True)
    groups = grouping.group(scored, tokens_of=lambda s: grouping.post_tokens(s.post))
    watch = [(w, re.compile(r"\b" + re.escape(w.strip()) + r"\b", re.I)) for w in watch_words or [] if w.strip()]
    ideas: list[Idea] = []
    for g in groups:
        idea = _make_idea(g, profile, proofs or [], now)
        pens = list(dict.fromkeys(penalties[sp.post.uid] for sp in g if sp.post.uid in penalties))
        if pens:
            idea.penalties = pens
            idea.total *= 0.8 ** min(len(pens), 2)
            idea.reasons.extend(f"lower score: {r}" for r in pens)
        week = 7 * 86400
        dated = [sp for sp in g if not _no_date(sp.post)]  # undated posts cannot show a trend
        idea.recent_posts = sum(1 for sp in dated if now - sp.post.created_utc <= week)
        previous = sum(1 for sp in dated if week < now - sp.post.created_utc <= 2 * week)
        idea.rising = idea.recent_posts >= 2 and idea.recent_posts > previous
        if watch:
            text = " ".join(sp.post.title + " " + sp.post.text[:2000] for sp in g)
            idea.watch_hits = [w for w, rx in watch if rx.search(text)]
        ideas.append(idea)
    ideas.sort(key=lambda i: i.total, reverse=True)
    return ideas


def _make_idea(g: list[ScoredPost], profile: Profile, proofs: list[ProofPost], now: float) -> Idea:
    lead = g[0]
    # Short text for type/fit checks; signals are merged from the already-computed per-post results.
    text = "\n".join(sp.post.title for sp in g) + "\n" + lead.post.text[:3000]
    sig = signals.merge([sp.sig for sp in g])
    kind = signals.idea_type(text, sig)

    cats = Counter(c for sp in g for c in sp.sig.categories)
    buyers = Counter(b for sp in g for b in sp.sig.buyers)
    competitors: dict[str, list[str]] = {}
    for sp in g:
        for tool, complaints in sp.sig.competitors.items():
            competitors.setdefault(tool, [])
            competitors[tool].extend(c for c in complaints if c not in competitors[tool])
    competitors = dict(sorted(competitors.items(), key=lambda kv: len(kv[1]), reverse=True))

    reasons: list[str] = []
    for sp in g:
        for r in sp.reasons:
            if r not in reasons:
                reasons.append(r)
    if len(g) > 1:
        reasons.insert(0, f"{len(g)} similar posts")

    # ---- six ratings (1..5)
    engagement = sum(_engagement(sp.post) for sp in g)
    metoo = sum(sp.post.metoo or 0 for sp in g)
    demand = _scale(len(g) * 2 + engagement + 2 * math.log1p(metoo), [4, 8, 14, 22])
    money_pts = max(sp.sig.money_points for sp in g) + 0.5 * (len(g) - 1)
    money = _scale(money_pts, MONEY_STEPS)
    complained = sum(1 for c in competitors.values() if c)
    if not competitors:
        gap = 3
    else:
        gap = max(1, min(5, 2 + complained - (1 if len(competitors) >= 5 else 0)))
    effort = 4 if kind in ("workflow automation", "browser extension", "mini app") else 3
    if sig.hard_build:
        effort -= 2
    if "Regulated field (health, finance, legal)" in sig.red_flags:
        effort -= 1
    effort = max(1, min(5, effort))
    niche = all(sp.post.community not in ("HN", "HN comment") for sp in g)
    reach = 2 + (1 if niche else 0) + (1 if buyers else 0) + (1 if len({sp.post.community for sp in g}) > 1 else 0)
    reach = max(1, min(5, reach))
    fit = _fit(text, sig, kind, profile)
    ratings = Ratings(demand=demand, money=money, gap=gap, effort=effort, reach=reach, fit=fit,
                      rough=["gap", "effort", "reach", "fit"])

    red_flags = list(sig.red_flags)
    if "Crowded market" not in red_flags and sum(1 for c in competitors.values() if c) >= 4:
        red_flags.append("Crowded market")
    total = total_from(ratings.as_dict(), len(red_flags), any(sp.sig.has_money_signal for sp in g))

    idea = Idea(
        id=lead.post.uid,
        label=lead.post.title[:140],
        posts=[sp.post for sp in g],
        total=total,
        ratings=ratings,
        categories=[c for c, _ in cats.most_common()] or sig.categories,
        idea_type=kind,
        opportunity_type=sig.opportunity,
        buyers=[b for b, _ in buyers.most_common(3)],
        business_size=sig.size,
        price_anchors=list(dict.fromkeys(a for sp in g for a in sp.sig.price_anchors))[:5],
        competitors=competitors,
        workaround=list(dict.fromkeys(_nice(w) for sp in g for w in sp.sig.workaround))[:5] if (sig.pain or sig.loss) else [],
        red_flags=red_flags,
        reasons=reasons,
    )
    idea.money_points = money_pts
    idea.proof = match_proof(idea, proofs)
    return idea


def apply_money_proof(idea: Idea, evidence: list) -> None:
    """Add money proof (brain/money.py) to the Money rating and the score.

    Each level found adds its points once (Verified 3, Listed price 2, Paid to build 1.5, Claimed 1) to the money
    points behind the rating, which is then scaled again (it never goes down). The score changes in proportion, so
    noise-filter penalties still apply.
    """
    idea.money_proof = list(evidence)
    if not evidence:
        return
    from .money import boost

    old = idea.ratings.money
    new = max(old, _scale(idea.money_points + boost(evidence), MONEY_STEPS))
    if new == old:
        return
    before = total_from(idea.ratings.as_dict(), len(idea.red_flags))
    idea.ratings.money = new
    after = total_from(idea.ratings.as_dict(), len(idea.red_flags))
    idea.total = min(100.0, idea.total * after / before) if before > 0 else idea.total
    idea.reasons.append("money proof: " + ", ".join(dict.fromkeys(e.level for e in evidence)))


def match_proof(idea: Idea, proofs: list[ProofPost], limit: int = 3) -> list[ProofPost]:
    """Revenue stories (from proof mode) that look like the same kind of product as this idea.

    Needs at least 2 shared title words, or 1 word plus a shared category, so one common word is not enough.
    The idea's own posts are skipped.
    """
    if not proofs:
        return []
    toks = grouping.tokens(" ".join(p.title for p in idea.posts))
    own = {p.uid for p in idea.posts}
    scored = []
    for pr in proofs:
        if pr.uids & own:
            continue
        ptoks = grouping.tokens(pr.post.title + " " + pr.post.text[:300])
        shared = len(toks & ptoks)
        cat = len(set(idea.categories) & set(pr.categories))
        s = shared * 2 + cat
        if shared >= 2 or (shared >= 1 and cat >= 1):
            scored.append((s, pr))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [pr for _, pr in scored[:limit]]
