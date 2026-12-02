"""Noise filters: spot posts that are not product ideas (bug reports, tutorials, hiring posts…).

Each rule can be switched off in Settings. Filters never delete anything: a post is either hidden
(shown in the Hidden list with the reason), kept with a lower score, or moved to the hiring list.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..models import Post
from .signals import NEGATIVE, Signals

HIDE, PENALTY, HIRING = "hide", "penalty", "hiring"


@dataclass
class Verdict:
    action: str  # hide | penalty | hiring
    rule: str  # filter id from config.FILTERS
    reason: str  # shown to the user


def _rx(*patterns: str, flags: int = re.I) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in patterns), flags)


HIRING_RX = _rx(
    r"\b(looking for|hiring|need|seeking|searching for) (a |an )?(freelance |experienced |good |skilled )?"
    r"(developer|dev|programmer|coder|engineer|freelancer|agency|web developer|app developer)s? "
    r"(to|who can|that can|for)\b",
    r"^\s*[\[(]hiring[\])]",
    r"\bwill pay (a |an )?(developer|dev|someone|freelancer) to (build|make|create|develop)\b",
    r"\bbudget (is|of) (around |about |roughly )?\$\s?\d",
)

BUG_SIGNS = [
    re.compile(r"\bsteps to reproduce\b|\brepro(duction)? steps\b|\bto reproduce\b", re.I),
    re.compile(r"\bexpected (behaviou?r|result|outcome)\b", re.I),
    re.compile(r"\bactual (behaviou?r|result|outcome)\b", re.I),
    re.compile(r"\b(stack ?trace|traceback|segfault|segmentation fault|panic:|exception in|uncaught|null pointer)\b", re.I),
    re.compile(r"(?i:\b(error|err|fatal)\s*[:\[]|\berror code\b)|\b[A-Z][a-zA-Z]+(Error|Exception)\b"),
    re.compile(r"\bv?\d+\.\d+\.\d+(-[\w.]+)?\b"),
    re.compile(r"```|^\s{4,}\S|^\s*at [\w.$]+\(", re.M),
    re.compile(r"^\s*\[?(bug|regression)\]?[:\s]|\b(regression|crash(es|ed|ing)?|broken since|no longer works|stopped working|"
               r"breaks (existing|my|the|all)|after (updating|upgrading)|since (updating|upgrading|version))\b", re.I),
    re.compile(r"\b(os|operating system|environment|version)\s*:\s*\S", re.I),
]
REQUEST_TITLE = _rx(r"^\s*[\[(]?(feature( request)?|request|proposal|enhancement|idea|rfc|suggestion)\b",
                    r"^\s*(add|allow|support|enable|make|let|provide|implement|expose|introduce|option to|ability to|"
                    r"please add|would be (nice|great))\b", r"\bfeature request\b")
BUG_TITLE = _rx(r"^\s*[\[(]\s*bug\s*[\])]", r"^\s*bug\s*:")
LAUNCH_TITLE = _rx(r"^\s*(show|launch) hn\b", r"^\s*\[?(launch|launching|introducing|announcing)\b")
SWITCHING = _rx(r"\bswitch(ing|ed)? to\b", r"\bmoving to\b", r"\bcancel+(ed|ing)?\b", r"\bleav(e|ing) (for|your)\b",
                r"\blooking for (an )?alternative\b", r"\bchurn")

ARTICLE_TITLE = _rx(
    r"^\s*\d+\s+(best|top|great|free|essential|useful|must|tools|ways|tips|things|lessons|mistakes|reasons|apps|steps|ai)\b",
    r"^\s*(how|why|what) i\b", r"^\s*my (plan|journey|experience|story|take|thoughts|year|first)\b",
    r"\b(complete|ultimate|beginner'?s?|definitive|quick|practical) guide\b", r"\bguide to\b", r"\btutorial\b",
    r"\bwhat i learned\b", r"\blessons (learned|from)\b", r"\bstep[- ]by[- ]step\b", r"^\s*(introduction|intro) to\b",
    r"\bis (dead|dying|the future)\b", r"^\s*here'?s (my|how|why|what)\b", r"\bdeep dive\b", r"\bcheat ?sheet\b",
    r"\b(roundup|weekly digest|newsletter #?\d+|issue #\d+)\b",
)
OPINION_TITLE = _rx(
    r"^\s*tell hn\b", r"^\s*(i'?m|i am) (scared|afraid|worried|tired|burned out|done|quitting)\b",
    r"^\s*what'?s left for\b", r"\bis (the )?(ai|it|this) (hype|bubble)\b", r"\bhype (cooling|dying|over)\b",
    r"^\s*(the )?elephant in the\b", r"\b(unpopular opinion|hot take|rant)\b",
)
ARTICLE_TAGS = {"tutorial", "beginners", "learning", "career", "discuss", "opinion", "watercooler", "news", "codenewbie",
                "webdev101", "guide"}

PERSONAL = _rx(
    r"\bmy (pc|laptop|computer|phone|iphone|ipad|mac|macbook|android|printer|router|photos|pictures|music|kids?|"
    r"family|home|desktop|monitor|keyboard|mouse|headphones|tv)\b",
    r"\bwindows (10|11|xp|7)\b", r"\bmacos\b", r"\bios \d+\b", r"\bicloud\b", r"\bgoogle photos\b", r"\bfor personal use\b",
    r"\b(refresh rate|wallpaper|dock|taskbar|bluetooth|wi-?fi|drivers?)\b",
)

SUPPORT_TITLE = _rx(r"^\s*(how (do|can|to|would)|is it possible to|can (i|you|we)|is there a way to)\b")


# Bluesky posts and App Store reviews are mostly chatter and rants; keep only those that ask for or wish for something.
WISH = _rx(r"\bi wish\b", r"\bwish (it|there|they|you)\b", r"\bwould (be|love) (nice|great|helpful|it if)\b",
           r"\bplease (add|make|let|allow|bring)\b", r"\bif only\b", r"\b(missing|lacks?|lacking)\b",
           r"\bno (way|option|ability) to\b", r"\bshould (be able|have|let|allow|add)\b",
           r"\b(can'?t|cannot|doesn'?t|does not|won'?t) (export|import|integrate|connect|customi[sz]e|add|attach|duplicate|clone)\b",
           r"\bneed (it|this app|the app) to\b", r"\bfeature\b", r"\bwould pay\b", r"\bi'?d pay\b",
           r"\b(looking for|recommend|is there) (a|an|any)\b", r"\balternative to\b.*\?")
SOFTWARE = _rx(r"\b(app|apps|tool|tools|software|saas|plugin|extension|platform|website|automat\w*|"
               r"spreadsheet|api|integration|workflow|crm|invoice\w*|template)\b")
# A clear "is there an app/tool…" ask: kept even when the topic touches the news.
SOFTWARE_ASK = _rx(r"\b(is there|looking for|wish there (was|were)|need|recommend) (an?|any|some) (\w+ ){0,2}"
                   r"(app|tool|software|plugin|extension|site|website|service|bot)\b")
POLITICS = _rx(r"\b(labou?r|tory|tories|democrats?|republicans?|trump|biden|government|election|senate|congress|"
               r"parliament|minister|president|genocide|war|tax(es)?|billion|gaza|israel|ukraine|russia|maga|liberals?)\b")
RANT = _rx(r"\b(scam|crooks?|refund|charged|overcharg\w*|rip ?off|subscription|too expensive|price|log ?in|"
           r"sign ?in|crash\w*|freez\w*|laggy|slow|never works|doesn'?t work|support (team )?(never|won'?t))\b")


def _no_wish(p: Post, pay_intent: bool) -> str | None:
    """Reason to hide an App Store review or Bluesky post that does not ask for anything, else None.

    These sources are mostly complaints and chatter, so they must show a wish, a question or a software ask.
    Other sources are not checked here.
    """
    text = f"{p.title}\n{p.text or ''}"
    if p.source == "appstore":
        if not WISH.search(text):
            return "a review with no wish for a missing feature (billing, login or general rant)"
        return None
    if p.source == "bluesky":
        if SOFTWARE_ASK.search(text):
            return None
        if POLITICS.search(text):
            return "news or politics, not a request for software"
        if pay_intent:
            return None
        if not SOFTWARE.search(text):
            return "not about software or tools"
        if not (WISH.search(text) or "?" in text):
            return "not asking for or wishing for anything"
    return None


def _bug_score(p: Post) -> int:
    """How strongly a post looks like a bug report. Feature requests need much more evidence."""
    text = p.title + "\n" + (p.text or "")
    n = sum(1 for rx in BUG_SIGNS if rx.search(text))
    tags = (p.tags or "").lower()
    if re.search(r"(^|,)\s*(type:\s*)?bug\b", tags) or BUG_TITLE.search(p.title):
        n += 3
    # Titled or labelled as a request: issue-template headings, versions and logs are context, not a bug.
    if REQUEST_TITLE.search(p.title):
        n -= 2
    if re.search(r"(^|,)\s*(type:\s*)?(enhancement|feature|feature request|kind/feature)\b", tags):
        n -= 2
    return n


def classify(p: Post, sig: Signals | None, filters: dict[str, bool]) -> Verdict | None:
    """Return what to do with a post, or None to treat it as a normal idea."""
    on = lambda rule: filters.get(rule, True)  # noqa: E731
    title = p.title or ""
    text = f"{title}\n{p.text or ''}"
    money = bool(sig and (sig.pay_intent or sig.current_spend))

    if on("hiring") and HIRING_RX.search(text[:1500]):
        return Verdict(HIRING, "hiring", "someone wants to pay to have this built")
    if on("too_short") and len(text.split()) < 15 and not p.comments_text and p.num_comments < 5 and p.score < 10:
        return Verdict(HIDE, "too_short", "too short to judge")
    if on("no_wish") and (why := _no_wish(p, bool(sig and sig.pay_intent))):
        return Verdict(HIDE, "no_wish", why)
    bug = _bug_score(p) if on("bug_report") else 0
    if bug >= 2:
        strong = bool(BUG_TITLE.search(title) or re.search(r"(^|,)\s*(type:\s*)?bug\b", (p.tags or "").lower()))
        if (money or SWITCHING.search(text)) and not strong:
            return Verdict(PENALTY, "bug_report", "looks like a bug report, but mentions money or switching tools")
        return Verdict(HIDE, "bug_report", "looks like a bug report")
    if on("self_promo") and LAUNCH_TITLE.search(title):
        return Verdict(HIDE, "self_promo", "a product launch, not a request (revenue stories still go to What earns)")
    if on("self_promo") and sig is not None and sig.self_promo and not title.rstrip().endswith("?") \
            and not sig.pay_intent and len(sig.pain) < 2:
        return Verdict(HIDE, "self_promo", "self-promotion, not a request")
    tags = {t.strip().lower() for t in (p.tags or "").split(",") if t.strip()}
    if on("article") and OPINION_TITLE.search(title) and not (sig and sig.pay_intent):
        return Verdict(HIDE, "article", "opinion or discussion thread, not a request")
    if on("article") and (ARTICLE_TITLE.search(title) or (p.source in ("devto", "feed") and tags & ARTICLE_TAGS)) \
            and not title.rstrip().endswith("?") and not (sig and sig.pay_intent):
        return Verdict(HIDE, "article", "tutorial, list or opinion piece")
    if on("personal_help") and sig is not None and not sig.business and not sig.has_money_signal \
            and (p.source == "stackexchange" or PERSONAL.search(text)):
        return Verdict(HIDE, "personal_help", "personal tech help, no business or money sign")
    if on("product_support") and sig is not None and SUPPORT_TITLE.search(title) and sig.competitors \
            and not any(sig.competitors.values()) and not NEGATIVE.search(text) and not sig.pay_intent:
        tool = next(iter(sig.competitors))
        return Verdict(PENALTY, "product_support", f"a how-to question about {tool}, not a gap")
    if on("answered") and "answered" in tags:
        return Verdict(PENALTY, "answered", "already has an accepted answer")
    return None


def dedupe(posts: list[Post]) -> list[Post]:
    """Merge exact repeats (same post seen in several subreddits or feeds): keep the best-scoring copy."""
    best: dict[str, Post] = {}
    for p in posts:
        key = re.sub(r"\W+", " ", (p.title + " " + (p.text or "")[:200]).lower()).strip()
        if not key:
            best[p.uid] = p
            continue
        cur = best.get(key)
        if cur is None:
            best[key] = p
        elif p.score + p.num_comments > cur.score + cur.num_comments:
            best[key] = p
    return list(best.values())
