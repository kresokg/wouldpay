"""High-level actions shared by the CLI, the web app and the MCP server."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Callable

from . import backup as dbbackup
from . import branches
from .brain import money as moneymod
from .brain import noise
from .brain import proof as proofmod
from .brain import score as scoring
from .brain import signals
from .brain import trend as trends
from .config import Settings
from .models import Idea, Post, ProofPost
from .config import LABELS
from .sources.base import SourceError
from .sources.devto import DevToSource
from .sources.appstore import AppStoreSource
from .sources.bluesky import BlueskySource
from .sources.feeds import FeedSource
from .sources.github import GitHubSource
from .sources.hn import HackerNewsSource
from .sources.reddit import RedditSource
from .sources.stackexchange import StackExchangeSource
from .sources.websearch import WebSearchSource
from .store import Store

Progress = Callable[[int, int, str], None]
log = logging.getLogger(__name__)


@dataclass
class SourceReport:
    """What one source did in one refresh."""
    label: str
    new: int = 0  # posts seen for the first time
    saved: int = 0  # posts saved (new or updated)
    requests: int = 0
    cached: int = 0  # jobs skipped because they were downloaded recently
    skipped: int = 0  # jobs skipped because the source kept failing or was blocked
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)


@dataclass
class RefreshResult:
    requests: int = 0
    cached: int = 0
    posts: int = 0
    new: int = 0
    errors: list[str] = field(default_factory=list)
    reddit_fallback: bool = False
    counts: dict[str, int] = field(default_factory=dict)
    watch: dict[str, list] = field(default_factory=dict)  # watch word -> new posts mentioning it
    sources: dict[str, SourceReport] = field(default_factory=dict)  # source id -> report
    mode: str = ""  # "since last refresh", "full (weekly)" or "last N days"
    cancelled: bool = False
    alerts: list[dict] = field(default_factory=list)  # ideas newly Growing, new money proof… (alerts.py)
    seconds: float = 0.0


class RefreshBusy(Exception):
    """Another refresh (web app, command line or daily timer) is already running."""


@dataclass
class Job:
    label: str
    key: str  # cache key
    run: Callable[[int], list[Post]]  # called with how many days back to collect
    source: str = ""  # source id, e.g. "hn"
    days: int | None = None  # the full window; None if the source has no date filter (feeds, App Store)
    max_age_hours: float | None = None  # re-use a download this long (None = settings.cache_hours)


def make_clients(settings: Settings, selected: set[str], overrides: dict | None = None) -> dict:
    """Create a client for each selected source (tests pass fakes through `overrides`)."""
    overrides = overrides or {}
    clients: dict = {}
    for sid in selected:
        if sid in overrides and overrides[sid] is not None:
            clients[sid] = overrides[sid]
        elif sid == "reddit":
            clients[sid] = RedditSource(settings.reddit_interval)
        elif sid == "hn":
            clients[sid] = HackerNewsSource(settings.hn_interval)
        elif sid == "stackexchange":
            clients[sid] = StackExchangeSource()
        elif sid == "github":
            clients[sid] = GitHubSource()
        elif sid == "devto":
            clients[sid] = DevToSource()
        elif sid == "search":
            clients[sid] = WebSearchSource()
        elif sid == "feeds":
            clients[sid] = FeedSource()
        elif sid == "bluesky":
            clients[sid] = BlueskySource()
        elif sid == "appstore":
            clients[sid] = AppStoreSource(country=settings.appstore_country)
    return clients


def reddit_period(days: int) -> str:
    """Reddit has no "since" date, only fixed periods: pick the smallest one that covers `days`."""
    if days <= 1:
        return "day"
    if days <= 7:
        return "week"
    if days <= 31:
        return "month"
    return "year" if days <= 366 else "all"


def plan_jobs(settings: Settings, reddit=None, hn=None, clients: dict | None = None) -> list[Job]:
    """Fast, open sources first; Reddit last (slow on purpose, may be blocked). The general searches run only
    while the general branch is on (config.GENERAL_BRANCH); switched-on branch packs add their own weekly jobs."""
    c = dict(clients or {})
    if reddit is not None:
        c["reddit"] = reddit
    if hn is not None:
        c["hn"] = hn
    jobs: list[Job] = []
    # The general searches (your per-source settings) belong to the general branch: off with it.
    g = c if settings.general_on else {}
    days, slow_days = settings.days, max(settings.days, 90)
    if (h := g.get("hn")) is not None:
        for q in settings.hn_phrases:
            jobs.append(Job(f"Hacker News '{q}'", f"hn:{q}", lambda d, q=q: h.search(q, d), "hn", days))
        jobs.append(Job("Ask HN", "hn:ask_hn", lambda d: h.search("", d, "ask_hn"), "hn", days))
        for q in settings.hn_wish_phrases:  # "Ask HN: what do you wish existed?" threads and their answers
            jobs.append(Job(f"Ask HN '{q}'", f"hn:wish:{q}", lambda d, q=q: h.search(q, d, "(ask_hn,comment)"), "hn",
                            slow_days))
        for q in settings.hn_proof_phrases:
            jobs.append(Job(f"Show HN proof '{q}'", f"hn:proof:{q}", lambda d, q=q: h.search(q, d, "show_hn"), "hn",
                            settings.proof_days))
    if (se := g.get("stackexchange")) is not None:
        for site in settings.se_sites:
            for q in settings.se_phrases:
                jobs.append(Job(f"Stack Exchange {site} '{q}'", f"se:{site}:{q}",
                                lambda d, site=site, q=q: se.search(q, site, d), "stackexchange", slow_days))
    if (gh := g.get("github")) is not None:
        for q in settings.github_queries:
            jobs.append(Job(f"GitHub issues {q}", f"gh:{q}:{settings.github_labels}:{settings.github_skip_bugs}",
                            lambda d, q=q: gh.search(q, d, settings.github_min_reactions, settings.github_labels,
                                                     settings.github_skip_bugs), "github", slow_days))
    if (dv := g.get("devto")) is not None:
        for tag in settings.devto_tags:
            jobs.append(Job(f"dev.to #{tag}", f"devto:{tag}", lambda d, tag=tag: dv.by_tag(tag, d), "devto", days))
    if (ws := c.get("search")) is not None and getattr(ws, "ready", True):
        for q in settings.web_query_list:
            b = settings.branch_of(q)
            if settings.general_on or b:  # your searches attached to a branch run even with the general branch off
                jobs.append(Job(f"Web search {q}", f"web:{q}", with_branch(lambda d, q=q: ws.search(q, d), b),
                                "search", days))
    if (bs := g.get("bluesky")) is not None:
        for q in settings.bluesky_queries:
            jobs.append(Job(f"Bluesky {q}", f"bluesky:{q}", lambda d, q=q: bs.search(q, d), "bluesky", days))
    if (ap := g.get("appstore")) is not None:
        for term in settings.appstore_terms:
            jobs.append(Job(f"App Store reviews '{term}'", f"appstore:{settings.appstore_country}:{term}",
                            lambda d, term=term: ap.search_reviews(term, settings.appstore_apps_per_term), "appstore"))
    if (fd := c.get("feeds")) is not None:
        for url, label in settings.feed_list:
            b = settings.branch_of(url)
            if settings.general_on or b:  # your feeds attached to a branch run even with the general branch off
                jobs.append(Job(f"Feed {(label or url)[:50]}", f"feed:{url}",
                                with_branch(lambda d, url=url, label=label: fd.fetch(url, label), b), "feeds"))
    jobs += pack_jobs(settings, c, {j.key for j in jobs})
    if (rd := g.get("reddit")) is not None:
        for sub in settings.all_subreddits:
            jobs.append(Job(f"Reddit r/{sub}", f"reddit:top:{sub}", lambda d, s=sub: rd.subreddit_top(s, reddit_period(d)),
                            "reddit", days))
        for q in settings.search_phrases:
            jobs.append(Job(f"Reddit search {q}", f"reddit:search:{q}", lambda d, q=q: rd.search(q, reddit_period(d)),
                            "reddit", days))
        proof_q = 'MRR OR revenue OR "paying customers" OR "sold my"'
        for sub in settings.proof_subreddits:
            jobs.append(Job(f"Proof r/{sub}", f"reddit:proof:{sub}", lambda d, s=sub: rd.search(proof_q, reddit_period(d), s),
                            "reddit", settings.proof_days))
    return jobs


BRANCH_TAG = "branch:"


def with_branch(run: Callable[[int], list[Post]], branch: str | None) -> Callable[[int], list[Post]]:
    """Wrap a job so every post it returns is tagged "branch:<id>" (nothing changes when branch is None)."""
    if not branch:
        return run

    def tagged(d: int) -> list[Post]:
        posts = run(d)
        for p in posts:
            add_branch_tag(p, branch)
        return posts
    return tagged


def add_branch_tag(p: Post, branch: str) -> None:
    tag = BRANCH_TAG + branch
    tags = [t for t in (p.tags or "").split(",") if t]
    if tag not in tags:
        p.tags = ",".join([*tags, tag])


def pack_jobs(settings: Settings, c: dict, planned: set[str]) -> list[Job]:
    """Jobs for the business branch packs that are on. Each runs at most once a week (PACK_CACHE_HOURS), and a
    search that another job already makes is not repeated. Reddit is only reached through Brave web search."""
    from .branches import web_queries
    from .config import PACK_CACHE_HOURS

    jobs: list[Job] = []
    days, slow_days = settings.days, max(settings.days, 90)

    for pid, pack in settings.active_packs.items():
        def add(job: Job, pid=pid) -> None:
            if job.key not in planned:
                planned.add(job.key)
                job.max_age_hours = PACK_CACHE_HOURS
                job.run = with_branch(job.run, pid)  # posts found by a pack carry its branch
                jobs.append(job)

        tag = f"[{pack['label'][:24]}]"
        if (ws := c.get("search")) is not None and getattr(ws, "ready", True):
            for q in web_queries(pack):
                add(Job(f"{tag} Web search {q}", f"web:{q}", lambda d, q=q: ws.search(q, d), "search", days))
        if (se := c.get("stackexchange")) is not None:
            for site in settings.se_sites:
                for q in pack.get("se_phrases", []):
                    add(Job(f"{tag} Stack Exchange {site} '{q}'", f"se:{site}:{q}",
                            lambda d, site=site, q=q: se.search(q, site, d), "stackexchange", slow_days))
        if (h := c.get("hn")) is not None:
            for q in pack.get("hn_phrases", []):
                add(Job(f"{tag} Hacker News '{q}'", f"hn:{q}", lambda d, q=q: h.search(q, d), "hn", days))
        if (ap := c.get("appstore")) is not None:
            for term in pack.get("appstore_terms", []):
                add(Job(f"{tag} App Store reviews '{term}'", f"appstore:{settings.appstore_country}:{term}",
                        lambda d, term=term: ap.search_reviews(term, settings.appstore_apps_per_term), "appstore"))
        if (fd := c.get("feeds")) is not None:
            for label, url in pack.get("feeds", []):
                add(Job(f"{tag} Feed {label[:40]}", f"feed:{url}", lambda d, url=url, label=label: fd.fetch(url, label),
                        "feeds"))
    return jobs


REDDIT_BLOCK_KEY = "reddit:blocked"
REDDIT_BLOCK_HOURS = 3.0
REDDIT_ADVICE = ("Reddit closed its RSS feeds and new API access in late 2026. To keep getting Reddit posts, "
                 "untick Reddit (direct) and use Web search with a free Brave key (Settings).")
FULL_KEY = "refresh:full"  # fetch-log entry for the last full refresh
FULL_EVERY_DAYS = 7  # a "since last refresh" run becomes a full one this often, so votes and comments stay current
OVERLAP_DAYS = 1  # incremental runs look this much further back, so nothing posted around the last run is missed


def time_left(started: float, done: int, total: int) -> str:
    """A rough "about 3 min left" from the speed so far ("" until there is enough to go on)."""
    elapsed = time.time() - started
    if done < 3 or elapsed < 10 or done >= total:
        return ""
    left = elapsed / done * (total - done)
    if left < 60:
        return "under a minute left"
    return f"about {round(left / 60)} min left"


def job_days(job: Job, store: Store, incremental: bool, now: float) -> int:
    """How many days back this job should ask for: its full window, or since its last good download."""
    full = job.days or 0
    if not incremental or not job.days:
        return full
    last = store.fetched_at(job.key)
    if last is None:
        return full
    since = int((now - last) // 86400) + 1 + OVERLAP_DAYS
    return max(1, min(full, since))


def refresh(settings: Settings, store: Store, progress: Progress | None = None, force: bool = False,
            reddit=None, hn=None, sources: list[str] | set[str] | None = None,
            clients: dict | None = None, *, days: int | None = None, full: bool = False,
            cancel: Callable[[], bool] | None = None, trigger: str = "cli") -> RefreshResult:
    """Download new posts politely from the chosen sources (default: those ticked in settings).

    By default only posts since each job's last good download are asked for, and once every
    FULL_EVERY_DAYS days (or with `full` / `force`) the whole window is collected again.
    `days` collects exactly that many days back instead (and ignores the cache).
    Re-uses anything fetched in the last `cache_hours`. `cancel` is checked before every request.
    Raises RefreshBusy if another refresh is running. Every run is saved as a report (see Store.recent_runs).
    """
    token = store.acquire_refresh_lock(trigger)
    if token is None:
        running = store.refresh_running() or {}
        who = {"web": "the web app", "timer": "the daily timer", "cli": "the command line", "ai": "an AI tool"}.get(
            running.get("trigger", ""), "another window")
        at = time.strftime("%H:%M", time.localtime(running["started"])) if running.get("started") else "?"
        raise RefreshBusy(f"A refresh is already running (started by {who} at {at}). Wait for it to finish.")
    res = RefreshResult()
    started = time.time()
    status = "failed"
    try:
        _refresh(settings, store, progress, force, reddit, hn, sources, clients, days, full, cancel, token, res, started)
        status = "cancelled" if res.cancelled else ("warnings" if res.errors else "ok")
        if not res.cancelled:
            try:
                ideas = snapshot_trends(settings, store)  # weekly history per idea, kept past the time window
                from . import alerts
                found = alerts.watch_starred(settings, store, ideas, (clients or {}).get("search"),
                                             (clients or {}).get("appstore"), cancel)
                res.alerts = alerts.after_refresh(settings, store, ideas, found)
            except Exception as exc:  # noqa: BLE001 - a failed snapshot or alert never breaks the refresh
                log.warning("Trend snapshot or alerts failed: %s", exc)
            try:
                dbbackup.backup_now(store)  # one copy a day; a failed backup never breaks the refresh
            except Exception as exc:  # noqa: BLE001
                log.warning("Database backup failed: %s", exc)
        return res
    finally:
        res.seconds = time.time() - started
        try:
            store.save_run(started, res.seconds, trigger, status, report_data(res))
        finally:
            store.release_refresh_lock(token)


def report_data(res: RefreshResult) -> dict:
    """The saved form of a refresh report (small: a few KB)."""
    return {"mode": res.mode, "posts": res.posts, "new": res.new, "requests": res.requests, "cached": res.cached,
            "cancelled": res.cancelled, "errors": res.errors[:50],
            "sources": {sid: {**r.__dict__, "errors": r.errors[:20]} for sid, r in res.sources.items()}}


def _refresh(settings, store, progress, force, reddit, hn, sources, clients, days, full, cancel, token,
             res: RefreshResult, started: float) -> None:
    user_progress = progress or (lambda *_: None)
    cancel = cancel or (lambda: False)
    last_beat = [0.0]

    def progress(i: int, total: int, label: str) -> None:
        user_progress(i, total, label)
        if time.monotonic() - last_beat[0] >= 2 or i >= total:  # tell other windows, at most every 2 s
            last_beat[0] = time.monotonic()
            store.beat_refresh_lock(token, f"{i}/{total} · {label}")

    now = time.time()
    if days:
        from dataclasses import replace

        settings = replace(settings, days=int(days))
        incremental, ignore_cache = False, True
        res.mode = f"last {int(days)} days"
    else:
        incremental = not (full or force or not store.fresh(FULL_KEY, FULL_EVERY_DAYS * 24))
        ignore_cache = force
        res.mode = "since last refresh" if incremental else "full"

    selected = set(sources if sources is not None else settings.sources)

    def report(sid: str) -> SourceReport:
        if sid not in res.sources:
            res.sources[sid] = SourceReport(LABELS.get(sid, SOURCE_LABEL.get(sid, sid)))
        return res.sources[sid]

    if "reddit" in selected and not force and store.fresh(REDDIT_BLOCK_KEY, REDDIT_BLOCK_HOURS):
        selected.discard("reddit")
        msg = ("Reddit refused access recently, so it was skipped this time (it is retried after 3 hours). "
               + REDDIT_ADVICE)
        res.errors.append(msg)
        report("reddit").errors.append(msg)
    overrides = dict(clients or {})
    if reddit is not None:
        overrides["reddit"] = reddit
    if hn is not None:
        overrides["hn"] = hn
    c = make_clients(settings, selected, overrides)
    if "search" in c and not getattr(c["search"], "ready", True):
        msg = "Web search is ticked but has no Brave API key yet (add it in Settings)."
        res.errors.append(msg)
        report("search").errors.append(msg)
    if "feeds" in c and not settings.feed_list and not any(p.get("feeds") for p in settings.active_packs.values()):
        c.pop("feeds")
    reddit = c.get("reddit") if settings.general_on else None  # direct Reddit is part of the general searches
    jobs = plan_jobs(settings, clients=c)
    if not settings.general_on and not settings.active_packs and not settings.source_branches:
        msg = ("The general branch (Software, AI and automation) and every other branch pack are off, so nothing was "
               "searched. Switch one on in Settings → Business branches.")
        res.errors.append(msg)

    # Skip recently downloaded jobs up front, so the progress counts only requests that will really run.
    planned: list[Job] = []
    for job in jobs:
        if not ignore_cache and store.fresh(job.key, job.max_age_hours or settings.cache_hours):
            res.cached += 1
            report(job.source).cached += 1
        else:
            planned.append(job)
    per_source = {sid: sum(1 for j in planned if j.source == sid) for sid in {j.source for j in planned}}
    reddit_dead = reddit is None
    comments_steps = settings.count_comments_for_top if reddit is not None else 0
    total_steps = len(planned) + comments_steps
    failures: dict[str, int] = {}
    position: dict[str, int] = {}
    step = 0
    try:
        for job in planned:
            sid = job.source
            rep = report(sid)
            position[sid] = position.get(sid, 0) + 1
            if cancel():
                res.cancelled = True
                break
            progress(step, total_steps, f"{rep.label} · {position[sid]} of {per_source[sid]} · {job.label}")
            step += 1
            if (reddit_dead and sid == "reddit") or failures.get(sid, 0) >= 3:
                rep.skipped += 1  # blocked, or this source keeps failing: don't waste time on it in this run
                continue
            t0 = time.time()
            try:
                posts = job.run(job_days(job, store, incremental, now))
                saved, new = store.upsert_posts_counted(posts)
                res.requests += 1
                res.posts += saved
                rep.requests += 1
                rep.saved += saved
                rep.new += new
                store.log_fetch(job.key, True)
            except SourceError as exc:
                failures[sid] = failures.get(sid, 0) + 1
                res.errors.append(f"{job.label}: {exc}")
                rep.errors.append(f"{job.label}: {exc}")
                rep.requests += 1
                store.log_fetch(job.key, False)
                if sid == "reddit" and exc.status in (None, 401, 403, 404, 429):
                    # Blocked or rate-limited: stop asking Reddit for this run and for the next few hours.
                    reddit_dead = True
                    store.log_fetch(REDDIT_BLOCK_KEY, True)
                    msg = ("Reddit refused access, so the rest of Reddit was skipped. Other sources are still used. "
                           + REDDIT_ADVICE)
                    res.errors.append(msg)
                    rep.errors.append(msg)
            finally:
                rep.seconds += time.time() - t0
        res.reddit_fallback = bool(reddit is not None and getattr(reddit, "json_blocked", False) and not reddit_dead)

        # "Me too" counter: read comments of the current top Reddit posts.
        if (not res.cancelled and reddit is not None and settings.count_comments_for_top and not reddit_dead
                and not getattr(reddit, "json_blocked", False)):
            rep = report("reddit")
            posts = store.posts_since(settings.days)
            top = sorted((sp for p in posts if p.source == "reddit" and p.num_comments >= 3
                          and (sp := scoring.score_post(p)) is not None),
                         key=lambda s: s.score, reverse=True)[: settings.count_comments_for_top]
            del posts
            for j, sp in enumerate(top):
                if cancel():
                    res.cancelled = True
                    break
                progress(len(planned) + j, total_steps, f"Reddit · reading comments: {sp.post.title[:50]}")
                key = f"comments:{sp.post.uid}"
                if not force and store.fresh(key, settings.cache_hours * 4):
                    continue
                t0 = time.time()
                try:
                    text, metoo = reddit.comments(sp.post.url)
                    store.set_comments(sp.post.uid, text, metoo)
                    store.log_fetch(key, True)
                    res.requests += 1
                    rep.requests += 1
                except SourceError as exc:
                    res.errors.append(f"comments: {exc}")
                    rep.errors.append(f"comments: {exc}")
                    break
                finally:
                    rep.seconds += time.time() - t0
    except KeyboardInterrupt:  # Ctrl+C on the command line: keep what was saved and still write the report
        res.cancelled = True
    if not res.cancelled and not days and not incremental and res.requests:
        store.log_fetch(FULL_KEY, True)
    if not res.cancelled:
        refresh_trustmrr(settings, store, overrides.get("trustmrr"), res, report, force, cancel, progress, total_steps)
    res.new = sum(r.new for r in res.sources.values())
    res.counts = {LABELS.get(k, k): v for k, v in store.count_by_source().items()}
    progress(total_steps, total_steps, "Cancelled" if res.cancelled else "Done")
    res.watch = watch_matches(settings, store.new_posts_since(started)) if settings.watch_words else {}


TRUSTMRR_KEY = "trustmrr:startups"  # fetch-log entry for the weekly TrustMRR download
TRUSTMRR_EVERY_HOURS = 7 * 24


def refresh_trustmrr(settings: Settings, store: Store, client, res: RefreshResult, report, force: bool,
                     cancel, progress, total_steps: int) -> None:
    """Weekly: the top startups by verified revenue in the categories that matter here. Silent without a key."""
    from .sources.trustmrr import TrustMRRSource, categories_for, trustmrr_key

    if client is None:
        if not trustmrr_key():
            return
        client = TrustMRRSource()
    if not getattr(client, "ready", True) or (not force and store.fresh(TRUSTMRR_KEY, TRUSTMRR_EVERY_HOURS)):
        return
    rep = report("trustmrr")
    cats = categories_for(["marketing", "automation", "sales", "ecommerce", "finance", "developer", "operations"],
                          settings.branches)
    progress(total_steps, total_steps, f"{rep.label} · {len(cats)} categories (one request every 6.5 s)")
    t0 = time.time()
    try:
        rows = client.collect(cats, cancel)
        rep.requests += len(cats)
        res.requests += len(cats)
        if rows:
            store.replace_trustmrr(rows)
            rep.saved += len(rows)
            store.log_fetch(TRUSTMRR_KEY, True)
    except SourceError as exc:
        msg = f"TrustMRR: {exc}"
        if exc.status in (401, 403):
            msg += " (check the key in Settings; access can be refused under TrustMRR's acceptable-use policy)"
        res.errors.append(msg)
        rep.errors.append(msg)
        store.log_fetch(TRUSTMRR_KEY, False)
    finally:
        rep.seconds += time.time() - t0


SOURCE_LABEL = {"trustmrr": "TrustMRR (verified revenue)", "feeds": "RSS feeds", "search": "Web search (Brave)", "stackexchange": "Stack Exchange", "github": "GitHub"}


def import_posts(store: Store, content: str | bytes, filename: str = "", label: str | None = None,
                 branch: str | None = None) -> int:
    """Import posts from a CSV / JSON / text / RSS file or pasted text. Returns how many were saved.
    With `branch`, every post is tagged with that business branch."""
    from .sources import importer

    posts = importer.parse(content, filename, label)
    for p in posts:
        if branch:
            add_branch_tag(p, branch)
    return store.upsert_posts(posts)


def load_proof(settings: Settings, store: Store, posts: list[Post] | None = None) -> list[ProofPost]:
    """Revenue stories. Pass `posts` (at least `proof_days` old) to avoid reading the database again."""
    if posts is None:
        posts = store.posts_since(settings.proof_days)
    else:
        cutoff = time.time() - settings.proof_days * 86400
        posts = [p for p in posts if p.created_utc >= cutoff]
    found = [p for post in posts if (p := proofmod.extract(post)) is not None]
    return proofmod.dedupe(proofmod.rank(found))


@dataclass
class IdeaSet:
    ideas: list[Idea]  # what you see on the Ideas page
    hidden: list[dict]  # hidden by you, a noise filter or the AI check (with the reason)
    hiring: list[Post]  # "looking for a developer to build…" posts
    proofs: list[ProofPost] = field(default_factory=list)


def _hidden_entry(p: Post, reason: str, by: str, idea_id: str | None = None, label: str | None = None) -> dict:
    return {"uid": p.uid, "idea_id": idea_id or p.uid, "title": label or p.title, "url": p.url, "source": p.source,
            "community": p.community, "reason": reason, "by": by}


def ai_result(store_rows: dict[str, dict], idea_id: str) -> dict | None:
    row = store_rows.get(idea_id)
    if not row:
        return None
    try:
        data = json.loads(row["content"])
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def analyze(settings: Settings, store: Store, days: int | None = None) -> IdeaSet:
    """Everything the Ideas page needs: ranked ideas, the hidden list and the hiring list."""
    window = days or settings.days
    # Read the database once, for the longest window needed, and cut the shorter windows from that list.
    everything = store.posts_since(max(window, settings.proof_days, settings.appstore_days))
    proofs = load_proof(settings, store, everything)
    proof_ids = {uid for pr in proofs for uid in pr.uids}
    now = time.time()
    cutoff, app_cutoff = now - window * 86400, now - max(window, settings.appstore_days) * 86400
    # App Store reviews come back older, and stay relevant longer.
    posts = [p for p in everything if p.created_utc >= (app_cutoff if p.source == "appstore" else cutoff)]
    del everything
    if settings.filters.get("duplicates", True):
        posts = noise.dedupe(posts)
    rows = store.hidden_rows()
    visible: list[Post] = []
    hidden: list[dict] = []
    hiring: list[Post] = []
    penalties: dict[str, str] = {}
    for p in posts:
        row = rows.get(p.uid)
        if row and row["state"] == "deleted":
            continue
        if row and row["state"] == "hidden":
            hidden.append(_hidden_entry(p, row["reason"] or "hidden by you", row["by"], row["idea_id"], row["label"]))
            continue
        if row is None and p.uid not in proof_ids:
            text = p.full_text + ("\n" + p.comments_text if p.comments_text else "")
            v = _classify(p, text, settings.filters)
            if v is not None:
                if v.action == noise.HIRING:
                    hiring.append(p)
                    continue
                if v.action == noise.HIDE:
                    hidden.append(_hidden_entry(p, v.reason, "filter"))
                    continue
                penalties[p.uid] = v.reason
        visible.append(p)
    ideas = scoring.build_ideas(visible, settings.profile, proofs, penalties=penalties, watch_words=settings.watch_words)
    _carry_over_ids(store, ideas)
    apply_trends(ideas, store.idea_days(), now)
    _apply_market(store, ideas)
    branches.tag_ideas(ideas, settings.all_packs)
    limit_watch_hits(settings, ideas)
    from .brain import mine
    mine.match(ideas, store.my_ideas())
    add_money_proof(store, ideas, hiring + [p for p in visible if moneymod.is_upwork(p)])

    # AI ratings: an AI card wins over the quick "AI check".
    cards, checks = store.analyses("card"), store.analyses("check")
    shown: list[Idea] = []
    for idea in ideas:
        res = ai_result(cards, idea.id) or ai_result(checks, idea.id)
        if res and isinstance(res.get("ratings"), dict):
            try:
                r = {k: int(v) for k, v in res["ratings"].items() if str(v).strip().isdigit()}
            except (TypeError, ValueError):
                r = {}
            if r:
                idea.ai_ratings = r
                idea.ai_total = scoring.total_from(r, len(res.get("red_flags") or []) if "red_flags" in res else len(idea.red_flags))
        ptype = str((res or {}).get("post_type") or "product idea").lower()
        state = rows.get(idea.id, {}).get("state")
        if state == "deleted":
            continue
        kept = state == "kept"
        if res and ptype and "product idea" not in ptype and not kept:
            hidden.append(_hidden_entry(idea.posts[0], f"AI: {ptype}" + (f" ({res.get('reason')})" if res.get("reason") else ""),
                                        "ai", idea.id, idea.label))
            continue
        shown.append(idea)
    hiring.sort(key=lambda p: p.created_utc, reverse=True)
    return IdeaSet(shown, hidden, hiring, proofs)


_VERDICTS: dict[tuple, object] = {}


def _classify(p: Post, text: str, filters: dict[str, bool]):
    """noise.classify, remembered between re-scores (the Ideas page re-scores after every change).
    The key holds everything classify reads, so an edited post or a changed filter is checked again."""
    key = (p.uid, hash((p.title, p.text, p.tags, p.source, p.score, p.num_comments, text)),
           tuple(sorted(filters.items())))
    if key not in _VERDICTS:
        if len(_VERDICTS) > 50_000:
            _VERDICTS.clear()
        _VERDICTS[key] = noise.classify(p, signals.detect(text), filters)
    return _VERDICTS[key]


def _carry_over_ids(store: Store, ideas: list[Idea]) -> None:
    """An idea's id is the uid of its best post, so it changes when a better post joins the group.
    Stars, notes and AI answers saved under another post of the same idea move to the current id."""
    saved = store.saved_idea_ids()
    if not saved:
        return
    moves: dict[str, str] = {}
    for idea in ideas:
        for p in idea.posts[1:]:
            if p.uid in saved and p.uid != idea.id:
                moves[p.uid] = idea.id
    store.move_idea_ids(moves)


def _apply_market(store: Store, ideas: list[Idea]) -> None:
    """Demand vs supply for ideas with a saved competitor check (after trends, which it uses)."""
    from .brain import pricing
    from .validate import KIND

    checks = store.analyses(KIND)
    for idea in ideas:
        if idea.id in checks:
            idea.market = pricing.market(idea.ratings.demand, idea.trend, ai_result(checks, idea.id))


def add_money_proof(store: Store, ideas: list[Idea], jobs: list[Post]) -> None:
    """Money proof for each idea (verified TrustMRR revenue, listed prices from saved competitor checks, Upwork
    budgets, claimed revenue posts), fed into the Money rating. Then ideas are sorted by score again."""
    from .validate import KIND

    startups = store.trustmrr_rows()
    checks = store.analyses(KIND)
    from .brain import pricing

    for idea in ideas:
        check = ai_result(checks, idea.id)
        evidence = moneymod.collect(idea, startups, check, jobs)
        scoring.apply_money_proof(idea, evidence)
        budgets = [e.label.split(" · ")[0] for e in evidence if e.level == moneymod.PAID]
        idea.pricing = pricing.suggest(check, budgets)
    ideas.sort(key=lambda i: i.total, reverse=True)


def apply_trends(ideas: list[Idea], history: dict[str, dict[str, int]], now: float | None = None) -> None:
    """Weekly post counts and the Growing / Steady / Fading label for each idea.

    Saved history is looked up under every post of the idea (an idea's id is its best post, which can change)."""
    for idea in ideas:
        merged: dict[str, int] = {}
        for p in idea.posts:
            for day, n in history.get(p.uid, {}).items():
                merged[day] = max(merged.get(day, 0), n)
        idea.weekly = trends.weekly_counts(idea.posts, now, merged)
        idea.trend = trends.label(idea.weekly)


def snapshot_trends(settings: Settings, store: Store) -> list[Idea]:
    """Save posts per idea per day (called after each refresh). Returns the ideas, for the alerts."""
    ideas = analyze(settings, store).ideas
    counts = {i.id: c for i in ideas if (c := trends.daily_counts(i.posts))}
    store.save_idea_days(counts)
    return ideas


def load_ideas(settings: Settings, store: Store, days: int | None = None) -> list[Idea]:
    return analyze(settings, store, days).ideas


def hide_idea(store: Store, idea: Idea, reason: str = "", by: str = "you") -> None:
    store.hide([p.uid for p in idea.posts], idea.id, idea.label, reason or "hidden by you", by)


def watch_matches(settings: Settings, posts: list[Post]) -> dict[str, list[Post]]:
    """New posts that mention one of your watch words."""
    import re

    out: dict[str, list[Post]] = {}
    packs = settings.all_packs
    for w in settings.watch_words:
        if not w.strip():
            continue
        rx = re.compile(r"\b" + re.escape(w.strip()) + r"\b", re.I)
        hits = [p for p in posts if rx.search(p.title + " " + (p.text or "")[:3000])]
        limit = set((settings.watch_branches or {}).get(w) or [])
        if limit:  # only posts of those branches (tagged, or matching the branch's words or communities)
            hits = [p for p in hits if limit & set(post_branches(p, packs))]
        if hits:
            out[w] = hits
    return out


def post_branches(p: Post, packs: dict[str, dict]) -> list[str]:
    tagged = [t[len(BRANCH_TAG):] for t in (p.tags or "").split(",") if t.startswith(BRANCH_TAG)]
    return [*tagged, *branches.match_branches(p.title + " " + (p.text or "")[:600], {p.community}, packs)]


def limit_watch_hits(settings: Settings, ideas: list[Idea]) -> None:
    """Drop watch-word hits on ideas outside the branches a word is limited to."""
    limits = {w: set(b) for w, b in (settings.watch_branches or {}).items() if b}
    if not limits:
        return
    for i in ideas:
        i.watch_hits = [w for w in i.watch_hits if w not in limits or limits[w] & set(i.branches)]


STRONG_MONEY = 4  # Money rating (out of 5) that counts as a strong money signal


def filter_ideas(ideas: list[Idea], category: str | None = None, source: str | None = None,
                 query: str | None = None, min_score: float = 0, hide_flagged: bool = False,
                 sort_by: str = "score", watch_only: bool = False, rising_only: bool = False,
                 trend: str | None = None, branch: str | None = None, sweet_only: bool = False) -> list[Idea]:
    """Ideas matching the filters, sorted. `trend` is Growing, Steady or Fading (any case); `branch` a pack id;
    `sort_by` is score,
    ai, newest, rising, growing, strong_money or a rating name."""
    out = []
    want_trend = (trend or "").strip().capitalize()
    q = (query or "").lower().strip()
    for i in ideas:
        if category and category != "all" and category not in i.categories and category != i.idea_type:
            continue
        if source and source != "all" and source not in i.sources and LABELS.get(source) not in [LABELS.get(x) for x in i.sources]:
            continue
        if q and q not in (i.label + " " + " ".join(p.text[:500] for p in i.posts)).lower():
            continue
        if i.total < min_score:
            continue
        if hide_flagged and i.red_flags:
            continue
        if watch_only and not i.watch_hits:
            continue
        if rising_only and not i.rising:
            continue
        if want_trend and want_trend != "All" and i.trend != want_trend:
            continue
        if branch and branch != "all" and branch not in i.branches:
            continue
        if sweet_only and not i.market.get("sweet_spot"):
            continue
        out.append(i)
    if sort_by == "strong_money":
        out = [i for i in out if i.ratings.money >= STRONG_MONEY]
        sort_by = "money"
    if sort_by == "ai":
        out.sort(key=lambda i: (i.ai_total is not None, i.ai_total or 0, i.total), reverse=True)
    elif sort_by == "newest":
        out.sort(key=lambda i: i.added, reverse=True)
    elif sort_by == "sweet_spot":
        out.sort(key=lambda i: (bool(i.market.get("sweet_spot")), i.market.get("gap", -9), i.total), reverse=True)
    elif sort_by == "growing":
        out.sort(key=lambda i: (i.trend == trends.GROWING, trends.growth(i.weekly), i.total), reverse=True)
    elif sort_by == "rising":
        out.sort(key=lambda i: (i.rising, i.recent_posts, i.total), reverse=True)
    elif sort_by and sort_by != "score":
        out.sort(key=lambda i: (getattr(i.ratings, sort_by, 0), i.total), reverse=True)
    return out


def find_idea(ideas: list[Idea], idea_id: str) -> Idea | None:
    return next((i for i in ideas if i.id == idea_id or any(p.uid == idea_id for p in i.posts)), None)


def weekly_digest(settings: Settings, store: Store, top: int = 5) -> tuple[list[Idea], str]:
    from .report import ideas_markdown

    ideas = load_ideas(settings, store, days=7)[:top]
    md = ideas_markdown(ideas, title=f"Weekly digest, {time.strftime('%Y-%m-%d')}")
    return ideas, md
