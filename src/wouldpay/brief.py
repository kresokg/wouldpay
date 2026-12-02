""""Start building" brief: a short build spec for one idea, ready to hand to Claude Code or any coding AI."""

from __future__ import annotations

import re
import time
from pathlib import Path

from .config import Profile, data_dir
from .models import Idea

MVP_BY_TYPE = {
    "browser extension": ["Popup with the one main action", "Works on the 1 or 2 sites from the posts",
                          "Local storage for settings, no account", "Simple export (CSV or copy)"],
    "workflow automation": ["Connect the two tools named in the posts (official APIs or webhooks)",
                            "One trigger and one action, set up in under 5 minutes", "Run log with clear errors",
                            "Email or Slack alert when something fails"],
    "API": ["One endpoint that solves the core job", "API keys and simple usage limits", "Docs page with copy-paste examples",
            "Usage dashboard"],
    "marketing tool": ["Connect one data source (e.g. an ad or analytics account)", "One report or action the posts ask for",
                       "Scheduled email/PDF report", "Agency-friendly: several clients in one account"],
    "SaaS": ["Sign-up and one workspace", "The single core workflow from the posts", "Import from the spreadsheet they use today",
             "Stripe checkout with one paid plan"],
    "mini app": ["Single-page app that does the one job", "No account for the free version", "Paid unlock for the heavy use case",
                 "Share or export result"],
}


def slug(text: str) -> str:
    """Safe file name from an idea label (max 60 chars)."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "idea"


def build_brief(idea: Idea, profile: Profile, card: dict | None = None, note: str = "") -> str:
    """Markdown build spec for one idea. Uses the AI card's answers where there is one, else rule-based defaults.

    Keeps the MVP small on purpose and starts with validation steps, since post claims are unverified.
    """
    card = card or {}
    lead = idea.posts[0]
    lines = [f"# Build brief: {idea.label}", "",
             f"_Made by WouldPay on {time.strftime('%Y-%m-%d')}. Claims in posts are unverified._", ""]

    lines += ["## Problem", card.get("problem") or _first_sentences(lead.title + ("" if lead.title.rstrip()[-1:] in ".?!" else ".") + " " + (lead.text or ""), 3), ""]
    who = card.get("who_has_it") or (", ".join(idea.buyers) + (f" ({idea.business_size})" if idea.business_size else "")) or "unclear, check the posts"
    lines += ["## Who has it and who pays", f"- Has the problem: {who}", f"- Pays: {card.get('who_pays') or 'the business owner or team lead'}", ""]

    lines += ["## Evidence"]
    lines += [f"- {r}" for r in idea.reasons[:6]]
    if card.get("money_quote"):
        lines.append(f"- Money quote: “{card['money_quote']}”")
    for a in idea.price_anchors[:3]:
        lines.append(f"- Price mention: “{a}”")
    if idea.proof:
        lines += [f"- Similar product: {p.headline}" for p in idea.proof[:2]]
    lines += ["", "Posts:", ""] + [f"- [{p.title[:100]}]({p.url}) ({p.community}, {p.score} points, {p.num_comments} comments)"
                                for p in idea.posts[:6]] + [""]

    if idea.competitors or card.get("competitors"):
        lines += ["## Competitors and their weak spots"]
        if card.get("competitors"):
            lines.append(str(card["competitors"]))
        for tool, complaints in list(idea.competitors.items())[:6]:
            lines.append(f"- {tool}" + (f": “{complaints[0][:140]}”" if complaints else ""))
        lines.append("")
    if idea.workaround:
        lines += ["## What they do today", ", ".join(idea.workaround), ""]

    lines += ["## Product", card.get("product") or f"A {idea.idea_type} that solves the problem above "
              f"({idea.opportunity_type}).", ""]
    lines += ["## MVP scope (build only this first)"]
    if card.get("weekend_mvp"):
        lines.append(f"- {card['weekend_mvp']}")
    lines += [f"- {x}" for x in MVP_BY_TYPE.get(idea.idea_type, MVP_BY_TYPE["mini app"])]
    lines += ["- Leave out: teams, roles, mobile apps, integrations nobody asked for", ""]

    lines += ["## Pricing", card.get("price_guess") or _price_hint(idea), ""]
    lines += ["## Suggested stack", _stack(idea, profile), ""]
    lines += ["## Validate before and while building",
              "1. Reply to or message 5 to 10 people from the posts (follow each community's rules).",
              "2. Put up a one-page site with the price and a waitlist or pre-order button.",
              "3. Build the MVP only if at least 3 people say yes to the price.", ""]
    if note:
        lines += ["## My notes", note, ""]
    lines += ["## Instructions for the coding assistant",
              "- Build the MVP scope above, nothing more. Ask before adding features.",
              "- Keep it simple to run locally first; add hosting and payments last.",
              "- Write a README with setup steps and a short test for the core workflow.", ""]
    return "\n".join(lines)


def save_brief(idea: Idea, text: str, folder: Path | None = None) -> Path:
    """Write the brief to `<data dir>/briefs/<slug>.md` (overwrites a brief for the same idea) and return its path."""
    folder = folder or data_dir() / "briefs"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{slug(idea.label)}.md"
    path.write_text(text, encoding="utf-8")
    return path


def _first_sentences(text: str, n: int) -> str:
    parts = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
    return " ".join(parts[:n])[:500]


def _price_hint(idea: Idea) -> str:
    if idea.price_anchors:
        return "Price below what they already pay (see price mentions above); start with one simple monthly plan."
    if idea.business_size == "solo":
        return "Try $9 to $19 per month for solo users."
    return "Try $19 to $49 per month for small teams; charge agencies per client."


def _stack(idea: Idea, profile: Profile) -> str:
    skills = " ".join(profile.skills).lower()
    if idea.idea_type == "browser extension":
        return "Chrome extension (Manifest V3, plain JavaScript or TypeScript), optional small backend for payments."
    if "python" in skills:
        if idea.idea_type in ("workflow automation", "API"):
            return "Python with FastAPI, a background job runner, SQLite or Postgres, Stripe for payments."
        return "Python with FastAPI (or NiceGUI for a quick UI), SQLite or Postgres, Stripe for payments."
    return "A web framework you know well, a simple database and Stripe for payments."
