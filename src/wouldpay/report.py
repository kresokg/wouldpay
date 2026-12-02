"""Markdown and CSV reports."""

from __future__ import annotations

import csv
import io
import time

from .models import Idea, ProofPost

RATING_NAMES = {"demand": "Demand", "money": "Money", "gap": "Competition gap", "effort": "Build ease",
                "reach": "Reach", "fit": "Fit with you"}


MONEY_NAMES = {"verified": "Verified", "listed": "Listed price", "paid": "Paid to build", "claimed": "Claimed"}
TREND_ICONS = {"Growing": "📈", "Steady": "➡", "Fading": "📉"}


def _age(ts: float) -> str:
    days = int((time.time() - ts) / 86400)
    return "today" if days < 1 else f"{days}d ago"


def idea_markdown(i: Idea, n: int | None = None) -> str:
    """One idea as a Markdown section. Rule-based (rough) ratings are marked with *."""
    head = f"## {n}. {i.label}" if n else f"## {i.label}"
    r = i.ratings.as_dict()
    rough = set(i.ratings.rough)
    lines = [
        head,
        "",
        f"**Score {i.total:.0f}/100**" + (f" · **AI score {i.ai_total:.0f}**" if i.ai_total is not None else "")
        + (" · 🔥 rising" if i.rising else "")
        + (f" · {TREND_ICONS.get(i.trend, '')} {i.trend} ({'-'.join(map(str, i.weekly))} posts/week)" if i.trend else "")
        + f" · {i.idea_type} · {i.opportunity_type} · {', '.join(i.categories) or 'general'}",
        "",
        " · ".join(f"{RATING_NAMES[k]} {v}/5{'*' if k in rough else ''}" for k, v in r.items()),
        "",
    ]
    if i.reasons:
        lines.append(f"- **Why it ranks:** {', '.join(i.reasons[:6])}")
    if i.buyers:
        lines.append(f"- **Likely buyers:** {', '.join(i.buyers)}" + (f" ({i.business_size})" if i.business_size else ""))
    if i.workaround:
        lines.append(f"- **Workarounds today:** {', '.join(i.workaround)}")
    if i.price_anchors:
        lines.append(f"- **Price anchors:** " + " | ".join(f"“{a}”" for a in i.price_anchors[:3]))
    if i.competitors:
        comp = []
        for tool, complaints in list(i.competitors.items())[:5]:
            comp.append(f"{tool}" + (f" (“{complaints[0][:100]}”)" if complaints else ""))
        lines.append(f"- **Competitors named:** " + "; ".join(comp))
    if i.red_flags:
        lines.append(f"- **Red flags:** {', '.join(i.red_flags)}")
    if i.pricing.get("most_charge"):
        tiers = ", ".join(f"{t['name']} ${t['usd_month']}" for t in i.pricing.get("tiers", []))
        lines.append(f"- **Price suggestion:** {i.pricing['most_charge']}" + (f" (plans: {tiers})" if tiers else ""))
    if i.market:
        lines.append(f"- **Demand vs supply:** demand {i.market['demand']}/5, supply {i.market['supply']}/5"
                     + (" · sweet spot" if i.market.get("sweet_spot") else ""))
    shown = [e for e in i.money_proof if e.level != "verified"]
    if shown:
        lines.append("- **Money proof:** " + " | ".join(
            f"{MONEY_NAMES[e.level]}: " + (f"[{e.label}]({e.url})" if e.url else e.label) for e in shown[:4]))
    verified = sum(e.level == "verified" for e in i.money_proof)
    if verified:  # TrustMRR data is not republished in reports; see it in the web app
        lines.append(f"- **Verified revenue:** {verified} similar startup(s) on TrustMRR (shown in the web app only)")
    lines.append("")
    lines.append("Posts:")
    for p in i.posts[:5]:
        lines.append(f"- [{p.title}]({p.url}) · {p.community} · {p.score} pts · {p.num_comments} comments · {_age(p.created_utc)}")
    lines.append("")
    return "\n".join(lines)


def ideas_markdown(ideas: list[Idea], title: str = "Software ideas people would pay for") -> str:
    """A full Markdown report of ideas, numbered in the given order."""
    out = [f"# {title}", "", f"Generated {time.strftime('%Y-%m-%d %H:%M')}. Ratings marked * are rough rule-based guesses.", ""]
    for n, i in enumerate(ideas, 1):
        out.append(idea_markdown(i, n))
    return "\n".join(out)


def proof_markdown(proofs: list[ProofPost]) -> str:
    """Revenue claims as a Markdown table, with a note that they are not verified."""
    out = ["# What is earning (claimed revenue)", "",
           "These numbers are claims people posted. They are not verified.", "",
           "| Claim | Product post | Categories | Source | Posted |", "| --- | --- | --- | --- | --- |"]
    for p in proofs:
        title = p.post.title.replace("|", "/")[:100]
        out.append(f"| {p.claim} | [{title}]({p.post.url}) | {', '.join(p.categories)} | {', '.join(p.communities)} "
                   f"| {time.strftime('%Y-%m-%d', time.localtime(p.post.created_utc))} |")
    return "\n".join(out) + "\n"


def ideas_csv(ideas: list[Idea]) -> str:
    """Ideas as CSV, one row each; list fields are joined with ";"."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["score", "idea", "type", "opportunity", "categories", "demand", "money", "gap", "effort", "reach",
                "fit", "buyers", "competitors", "red_flags", "posts", "link", "ai_score", "rising", "trend", "weekly_posts", "id"])
    for i in ideas:
        r = i.ratings
        w.writerow([round(i.total), i.label, i.idea_type, i.opportunity_type, ";".join(i.categories), r.demand, r.money,
                    r.gap, r.effort, r.reach, r.fit, ";".join(i.buyers), ";".join(i.competitors), ";".join(i.red_flags),
                    len(i.posts), i.posts[0].url, "" if i.ai_total is None else round(i.ai_total), i.rising, i.trend,
                    "-".join(map(str, i.weekly)), i.id])
    return buf.getvalue()


def proof_csv(proofs: list[ProofPost]) -> str:
    """Revenue claims as CSV, one row each; list fields are joined with ";"."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["claim", "monthly_usd", "customers", "sold", "title", "categories", "source", "posted", "also_posted_in",
                "link"])
    for p in proofs:
        w.writerow([p.claim, p.monthly_usd or "", p.customers or "", p.sold, p.post.title, ";".join(p.categories),
                    p.post.community, time.strftime("%Y-%m-%d", time.localtime(p.post.created_utc)),
                    ";".join(p.communities[1:]), p.post.url])
    return buf.getvalue()
