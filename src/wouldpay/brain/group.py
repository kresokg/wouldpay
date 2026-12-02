"""Group similar posts into one idea using simple word overlap (no AI needed)."""

from __future__ import annotations

import re
from functools import lru_cache

STOP = set("""
a about above after again against all am an and any are as at be because been before being below between both but by
can could did do does doing down during each few for from further had has have having he her here hers herself him
himself his how i if in into is it its itself just me more most my myself no nor not now of off on once only or other
our ours ourselves out over own same she should so some such than that the their theirs them themselves then there
these they this those through to too under until up very was we were what when where which while who whom why will
with would you your yours yourself yourselves im ive id dont cant doesnt isnt anyone someone something anything
there's thats what's whats use using used need needs want wants looking look help get getting got make making way
best good better like know really thing things tool tools app apps software is there any does recommend
recommendation recommendations question advice please thanks new one also still even much many every
week weekly month monthly day daily hour hours time times manually manual hand pay paid paying would
automate automated automatically automation spend spending losing lose money simple small copy paste pasting
problem issue issues trying tried work works working year years ask hn reddit something
""".split())

_WORD = re.compile(r"[a-z][a-z0-9+#.]{2,}")


@lru_cache(maxsize=20_000)
def tokens(text: str) -> frozenset[str]:
    """Cached: ideas are re-scored often and the same texts come back every time. Do not mutate the result."""
    out = set()
    for w in _WORD.findall(text.lower()):
        w = w.strip(".")
        if w in STOP or len(w) < 3:
            continue
        if w.endswith("ies") and len(w) > 4:
            w = w[:-3] + "y"
        elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
            w = w[:-1]
        out.add(w)
    return frozenset(out)


REVIEW_SUFFIX = re.compile(r"\s*\((\d)\u2605 review of (.+)\)\s*$")
# Footer that Discourse forum feeds add to every post ("5 posts - 5 participants  Read full topic")
BOILERPLATE = re.compile(r"\d+\s+posts?\s*-\s*\d+\s+participants?|read full topic|\(topic deleted by author\)", re.I)
_SITE = re.compile(r"^(?:https?://)?(?:www\.)?([^/\s]+)")


def own_text(post) -> str:
    """The words a post wrote itself, for grouping. Leaves out what is shared with unrelated posts:
    the "(N★ review of <App>)" part of App Store titles and the parent story title of comments."""
    title = post.title or ""
    if post.kind == "comment":
        title = ""  # a comment's title is its story's title, shared by every comment on that story
    else:
        title = REVIEW_SUFFIX.sub("", title)
    return f"{title} {BOILERPLATE.sub(' ', post.text or '')[:200]}"


def place_tokens(post) -> frozenset[str]:
    """Words of where a post lives (app name, community, site), which should not make two posts match."""
    parts = [post.community or ""]
    m = REVIEW_SUFFIX.search(post.title or "")
    if m:
        parts.append(m.group(2))
    if post.source == "search" and (site := _SITE.match(post.url or "")):
        parts.append(site.group(1).replace(".", " "))
    return tokens(" ".join(parts))


def post_tokens(post) -> frozenset[str]:
    """The words used to group a post: its own words without the names of its app, community or site."""
    return tokens(own_text(post)) - place_tokens(post)


def overlap(a: set[str], b: set[str]) -> float:
    """Symmetric similarity of two word sets (0..1): shared words / sqrt(|a| * |b|).

    Unlike dividing by the smaller set, a short text cannot match a long one on a few common words.
    """
    if not a or not b:
        return 0.0
    return len(a & b) / ((len(a) * len(b)) ** 0.5)


class _Group:
    """Members plus how often each word appears in them; the group's core words are those in at least half."""

    __slots__ = ("items", "counts", "core")

    def __init__(self, item, toks: frozenset[str]):
        self.items = [item]
        self.counts: dict[str, int] = dict.fromkeys(toks, 1)
        self.core: set[str] = set(toks)

    def add(self, item, toks: frozenset[str]) -> None:
        self.items.append(item)
        for t in toks:
            self.counts[t] = self.counts.get(t, 0) + 1
        need = (len(self.items) + 1) // 2
        self.core = {t for t, c in self.counts.items() if c >= need}


def group(items: list, text_of=None, threshold: float = 0.4, min_shared: int = 3, tokens_of=None) -> list[list]:
    """Greedy grouping. `items` must already be sorted best-first.

    Words come from `tokens_of(item)`, or `tokens(text_of(item))`. An item joins the most similar group
    if it shares at least `min_shared` of the group's core words and their overlap is at least `threshold`;
    otherwise it starts a new group. The first (best) item leads each group.
    """
    if tokens_of is None:
        tokens_of = lambda item: tokens(text_of(item))  # noqa: E731
    groups: list[_Group] = []
    for item in items:
        toks = tokens_of(item)
        best, best_sim = None, 0.0
        for g in groups:
            if len(toks & g.core) < min_shared:
                continue
            sim = overlap(toks, g.core)
            if sim > best_sim:
                best, best_sim = g, sim
        if best is not None and best_sim >= threshold:
            best.add(item, toks)
        else:
            groups.append(_Group(item, toks))
    return [g.items for g in groups]
