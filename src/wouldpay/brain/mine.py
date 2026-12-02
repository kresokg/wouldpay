"""Your own ideas: notes you add or import (stored locally), matched against collected ideas.

An idea "matches your idea" when its posts share at least 3 words with your note and the word overlap
(group.overlap, the same measure grouping uses) is at least 0.2. Notes can be long, so the bar is lower than
grouping's 0.4.
"""

from __future__ import annotations

import re

from ..models import Idea
from . import group as grouping

MIN_SHARED = 3
MIN_OVERLAP = 0.2


def split_notes(text: str) -> list[str]:
    """One note per block (blocks are separated by an empty line). Very short blocks are skipped."""
    blocks = [" ".join(b.split()) for b in re.split(r"\n\s*\n", text or "")]
    return [b[:2000] for b in blocks if len(b) >= 8]


def match(ideas: list[Idea], notes: list[dict]) -> None:
    """Set `idea.my_matches` to the notes ({id, text}) each idea matches, best first."""
    if not notes:
        return
    note_toks = [(n, grouping.tokens(n["text"])) for n in notes]
    for idea in ideas:
        toks = frozenset().union(*(grouping.post_tokens(p) for p in idea.posts[:5]))
        hits = []
        for n, nt in note_toks:
            shared = len(toks & nt)
            sim = grouping.overlap(toks, nt)
            if shared >= MIN_SHARED and sim >= MIN_OVERLAP:
                hits.append((sim, n))
        idea.my_matches = [{"id": n["id"], "text": n["text"][:120]} for _, n in sorted(hits, key=lambda x: -x[0])]
