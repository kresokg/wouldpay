"""Plain data objects shared by every part of the app.

Privacy rule: no usernames or profile data ever enter these objects.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Post:
    uid: str  # "<prefix>:<id>", unique across sources, e.g. "hn:123456", "gh:owner/repo#42", "se:superuser:99"
    # Source id: "hn", "reddit", "github", "bluesky", "devto", "stackexchange", "appstore", "feed", "search"
    # (web search, may hold Reddit posts) or "import". See config.LABELS.
    source: str
    community: str  # where it was posted: "r/sub", "Ask HN", "SE superuser", "App Store: <app>", a feed or site name
    title: str
    text: str
    score: int
    num_comments: int
    created_utc: float
    url: str
    kind: str = "post"  # "post" or "comment"
    comments_text: str = ""  # top comment bodies only, no authors
    metoo: int | None = None  # agreeing comments, None if not counted
    tags: str = ""  # comma-separated source tags/labels, plus "answered" for solved questions
    first_seen: float | None = None  # when this app first collected the post

    @property
    def full_text(self) -> str:
        return f"{self.title}\n{self.text}"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Ratings:
    demand: int = 1
    money: int = 1
    gap: int = 3
    effort: int = 3  # higher = easier to build
    reach: int = 3
    fit: int = 3
    rough: list[str] = field(default_factory=list)  # names guessed by rules

    def as_dict(self) -> dict[str, int]:
        return {k: getattr(self, k) for k in ("demand", "money", "gap", "effort", "reach", "fit")}


@dataclass
class Idea:
    id: str  # uid of the lead post
    label: str
    posts: list[Post]
    total: float = 0.0
    ratings: Ratings = field(default_factory=Ratings)
    categories: list[str] = field(default_factory=list)
    idea_type: str = "mini app"
    opportunity_type: str = "niche tool"
    buyers: list[str] = field(default_factory=list)
    business_size: str = ""
    price_anchors: list[str] = field(default_factory=list)
    competitors: dict[str, list[str]] = field(default_factory=dict)
    workaround: list[str] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    proof: list["ProofPost"] = field(default_factory=list)
    penalties: list[str] = field(default_factory=list)  # noise rules that lowered the score
    rising: bool = False
    recent_posts: int = 0  # posts in the last 7 days
    weekly: list[int] = field(default_factory=list)  # posts per week, last 8 weeks, oldest first (brain/trend.py)
    trend: str = ""  # "Growing", "Steady", "Fading" or "" (too few dated posts)
    branches: list[str] = field(default_factory=list)  # business branch pack ids (see wouldpay/branches.py)
    money_points: float = 0.0  # points behind the Money rating, before money proof (brain/score.py)
    money_proof: list = field(default_factory=list)  # brain.money.Evidence, strongest level first
    pricing: dict = field(default_factory=dict)  # price suggestion (brain/pricing.py), from a saved competitor check
    market: dict = field(default_factory=dict)  # demand vs supply (brain/pricing.py), only with a saved check
    my_matches: list[dict] = field(default_factory=list)  # your own idea notes it matches ({id, text}, brain/mine.py)
    watch_hits: list[str] = field(default_factory=list)
    ai_total: float | None = None  # score from the AI's ratings, once analysed
    ai_ratings: dict[str, int] | None = None

    @property
    def sources(self) -> list[str]:
        return sorted({p.source for p in self.posts})

    @property
    def added(self) -> tuple[float, float]:
        """Sort key for "newest added": when the idea first showed up here, then its newest post."""
        seen = [p.first_seen for p in self.posts if p.first_seen]
        newest_post = max((p.created_utc or 0 for p in self.posts), default=0)
        return (min(seen) if seen else newest_post, newest_post)

    def compact(self, snippet_len: int = 200) -> dict:
        """Small, token-friendly summary used by the MCP server and the AI layer."""
        lead = self.posts[0]
        return {
            "id": self.id,
            "idea": self.label,
            "score": round(self.total),
            "ratings": self.ratings.as_dict(),
            "rough_ratings": self.ratings.rough,
            "type": self.idea_type,
            "opportunity": self.opportunity_type,
            "categories": self.categories,
            "buyers": self.buyers,
            "price_anchors": self.price_anchors[:3],
            "competitors": {k: v[:1] for k, v in list(self.competitors.items())[:4]},
            "red_flags": self.red_flags,
            "why": self.reasons[:5],
            "posts": len(self.posts),
            "snippet": _snip(lead.text or lead.title, snippet_len),
            "link": lead.url,
            "proof": [p.headline for p in self.proof[:2]],
            **({"ai_score": round(self.ai_total)} if self.ai_total is not None else {}),
            **({"rising": True} if self.rising else {}),
            **({"trend": self.trend, "weekly_posts": self.weekly} if self.trend else {}),
            **({"branches": self.branches} if self.branches else {}),
            # TrustMRR data is never passed on (its terms forbid republishing and grounding AI): only a count.
            **({"money_proof": [e.compact() for e in self.money_proof if e.level != "verified"][:4]}
               if any(e.level != "verified" for e in self.money_proof) else {}),
            **({"matches_your_ideas": [m["text"][:80] for m in self.my_matches[:2]]} if self.my_matches else {}),
            **({"price_suggestion": {k: v for k, v in self.pricing.items() if k != "monthly_prices"}}
               if self.pricing else {}),
            **({"demand_vs_supply": {k: self.market[k] for k in ("demand", "supply", "sweet_spot")}}
               if self.market else {}),
            **({"verified_revenue_matches": n} if (n := sum(e.level == "verified" for e in self.money_proof)) else {}),
        }


@dataclass
class ProofPost:
    post: Post
    claim: str  # e.g. "$3k MRR"
    monthly_usd: float | None
    customers: int | None
    sold: bool
    categories: list[str] = field(default_factory=list)
    duplicates: list[Post] = field(default_factory=list)  # the same story cross-posted elsewhere

    @property
    def uids(self) -> set[str]:
        return {self.post.uid, *(d.uid for d in self.duplicates)}

    @property
    def communities(self) -> list[str]:
        return list(dict.fromkeys([self.post.community, *(d.community for d in self.duplicates)]))

    @property
    def headline(self) -> str:
        name = self.post.title if self.post.kind == "post" else " ".join(self.post.text.split())
        return f"{self.claim} (claimed): {name[:90]}"

    def compact(self) -> dict:
        return {
            "claim": self.claim,
            "monthly_usd": self.monthly_usd,
            "customers": self.customers,
            "sold": self.sold,
            "title": self.post.title,
            "categories": self.categories,
            "source": self.post.source,
            "link": self.post.url,
            "posted_utc": self.post.created_utc,
            **({"also_posted_in": self.communities[1:]} if self.duplicates else {}),
        }


def _snip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"
