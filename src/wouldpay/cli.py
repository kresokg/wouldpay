"""Command line interface: `wouldpay <command>`."""

from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from pathlib import Path

from . import __version__, pipeline, report
from .config import SOURCES, config_path, data_dir, load, save
from .store import STATUSES, Store


_progress_started = [0.0]


def _progress(i: int, total: int, label: str) -> None:
    if i == 0 or not _progress_started[0]:
        _progress_started[0] = time.time()
    left = pipeline.time_left(_progress_started[0], i, total)
    text = f"{label} · {left}" if left else label
    width = 28
    done = int(width * i / max(total, 1))
    sys.stderr.write(f"\r[{'#' * done}{'.' * (width - done)}] {i}/{total} {text[:70]:<70}")
    sys.stderr.flush()
    if i >= total:
        sys.stderr.write("\n")
        _progress_started[0] = 0.0


def _write(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print(f"Saved {out}")
    else:
        print(text)


TRIGGER_NAMES = {"web": "web app", "timer": "daily timer", "cli": "command line", "ai": "AI tool"}


def _fmt_seconds(sec: float) -> str:
    sec = float(sec or 0)
    return f"{sec:.1f} s" if sec < 60 else f"{int(sec // 60)} min {int(sec % 60)} s"


def source_table(sources: dict) -> str:
    """The per-source report as a plain text table. `sources` maps source id to a SourceReport or its dict."""
    rows = []
    for rep in sources.values():
        r = rep if isinstance(rep, dict) else rep.__dict__
        rows.append([r.get("label", "?"), r.get("new", 0), r.get("saved", 0), r.get("requests", 0), r.get("cached", 0),
                     len(r.get("errors") or []), f"{float(r.get('seconds') or 0):.1f}"])
    if not rows:
        return "(no sources were asked)"
    head = ["Source", "New", "Saved", "Requests", "Cached", "Errors", "Seconds"]
    total = ["Total"] + [sum(int(row[i]) for row in rows) for i in range(1, 6)] + [
        f"{sum(float(row[6]) for row in rows):.1f}"]
    table = [head] + rows + [total]
    w0 = max(len(str(row[0])) for row in table)
    wn = [max(len(str(row[i])) for row in table) for i in range(1, 7)]

    def line(row) -> str:
        return f"{str(row[0]):<{w0}}  " + "  ".join(f"{str(v):>{wn[i]}}" for i, v in enumerate(row[1:]))

    out = [line(head), "-" * len(line(head))] + [line(r) for r in rows] + ["-" * len(line(head)), line(total)]
    return "\n".join(out)


def cmd_refresh(args, settings, store) -> int:
    """`wouldpay refresh`: collect new posts from the chosen sources and print a per-source report.

    Returns 1 for bad options or when another refresh is running, 130 when cancelled, else 0.
    With --notify-watch (used by the daily timer) watch-word matches also go to a desktop notification.
    """
    chosen = [x.strip() for x in args.sources.split(",")] if getattr(args, "sources", None) else None
    unknown = [x for x in chosen or [] if x not in SOURCES]
    if unknown:
        print(f"Unknown source(s): {', '.join(unknown)}. Choose from: {', '.join(SOURCES)}")
        return 1
    days = getattr(args, "days", None)
    if days is not None and not 1 <= days <= 365:
        print("--days must be between 1 and 365.")
        return 1
    notify_watch = getattr(args, "notify_watch", False)
    print("Downloading public posts politely from: " + ", ".join(SOURCES[x][0] for x in (chosen or settings.sources)
                                                                  if x in SOURCES))
    try:
        res = pipeline.refresh(settings, store, _progress, force=getattr(args, "force", False), sources=chosen,
                               days=days, full=getattr(args, "full", False),
                               trigger="timer" if notify_watch else "cli")
    except pipeline.RefreshBusy as exc:
        print(exc)
        return 1
    if res.cancelled:
        print("Cancelled. Posts downloaded so far are saved, and this partial report is kept (see `wouldpay refresh-log`).")
    print(f"Mode: {res.mode}. Took {_fmt_seconds(res.seconds)}.")
    print(source_table(res.sources))
    print(f"New posts: {res.new}, posts saved: {res.posts}, requests: {res.requests}, cached: {res.cached}, "
          f"total in database: {store.count_posts()}")
    if res.reddit_fallback:
        print("Note: Reddit refused its JSON pages, so the RSS fallback was used (no upvote counts).")
    for e in res.errors[:10]:
        print("  !", e)
    if len(res.errors) > 10:
        print(f"  ! … and {len(res.errors) - 10} more (see `wouldpay refresh-log --details`)")
    for a in res.alerts[:10]:
        print("  *", a["text"])
    for word, posts in res.watch.items():
        print(f"Watch word '{word}': {len(posts)} new post(s), e.g. {posts[0].title[:80]}")
    if notify_watch:
        from . import notify
        msg = notify.watch_summary(res.watch)
        if msg:
            notify.send(*msg)
    return 130 if res.cancelled else 0


def cmd_refresh_log(args, settings, store) -> int:
    runs = store.recent_runs(args.top)
    if not runs:
        print("No refreshes saved yet. Run `wouldpay refresh`.")
        return 0
    running = store.refresh_running()
    if running:
        print(f"Running now: started by the {TRIGGER_NAMES.get(running['trigger'], running['trigger'])} at "
              f"{time.strftime('%H:%M', time.localtime(running['started']))} · {running.get('progress') or ''}")
    for i, run in enumerate(runs):
        d = run["data"] or {}
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(run["started"]))
        print(f"{when}  {run['status']:<9} {TRIGGER_NAMES.get(run['trigger'], run['trigger']):<12} "
              f"{d.get('mode', ''):<19} new {d.get('new', 0):>5}  saved {d.get('posts', 0):>5}  "
              f"requests {d.get('requests', 0):>4}  {_fmt_seconds(run['seconds'])}")
        if args.details or args.last:
            print("    " + source_table(d.get("sources") or {}).replace("\n", "\n    "))
            for e in (d.get("errors") or [])[:20]:
                print("    !", e)
            print()
        if args.last:
            break
    return 0


def keep_days(settings) -> int:
    """The longest time window any page uses: posts older than this are never shown, so clean-up may delete them."""
    return max(settings.days, settings.proof_days, settings.appstore_days)


def cmd_clean(args, settings, store) -> int:
    """`wouldpay clean`: delete old posts, one source's posts or all downloaded posts, then compact the database.

    Does nothing without --yes (only says what would go). Starred ideas and saved AI answers are always kept.
    """
    if store.refresh_running():
        print("A refresh is running. Clean up after it finishes.")
        return 1
    chosen = sum(bool(x) for x in (args.old, args.source, args.all_downloaded))
    if chosen != 1:
        print("Pick one: --old, --source NAME or --all-downloaded. Add --yes to really delete.")
        print(f"Database: {store.count_posts()} posts, {store.size_bytes() / 1e6:.1f} MB.")
        return 1
    if args.old:
        days = keep_days(settings)
        what = f"downloaded posts older than {days} days"
    elif args.source:
        what = f"all posts from {args.source}"
    else:
        what = "all downloaded posts (imported posts are kept)"
    if not args.yes:
        print(f"This would delete {what}. Posts behind starred ideas or saved AI answers are always kept. "
              "Run again with --yes to do it.")
        return 0
    if args.old:
        n = store.delete_older_than(days)
    elif args.source:
        n = store.delete_source(args.source)
    else:
        n = store.delete_downloaded()
    freed = store.compact()
    print(f"Deleted {n} posts ({what}). Freed {freed / 1e6:.1f} MB. {store.count_posts()} posts left, "
          f"database {store.size_bytes() / 1e6:.1f} MB.")
    if args.source or args.all_downloaded:
        print("The download cache for those posts was cleared, so the next refresh collects them again.")
    return 0


def _maybe_refresh(args, settings, store) -> None:
    if getattr(args, "refresh", False) or store.count_posts() == 0:
        cmd_refresh(argparse.Namespace(force=False, sources=None, notify_watch=False, days=None, full=False),
                    settings, store)


def cmd_import(args, settings, store) -> int:
    if args.branch and args.branch not in settings.all_packs:
        print(f"Unknown branch '{args.branch}'. Choose from: {', '.join(settings.all_packs)}")
        return 1
    total = 0
    for f in args.files:
        if f == "-":
            content, name = sys.stdin.read(), ""
        else:
            content, name = Path(f).read_bytes(), Path(f).name
        n = pipeline.import_posts(store, content, name, args.label, args.branch)
        print(f"Imported {n} posts from {f if f != '-' else 'standard input'}")
        total += n
    print(f"Total imported: {total}. They appear in ideas and proof like any other source (source: Imported)"
          + (f", under the branch {args.branch}." if args.branch else "."))
    return 0


def cmd_sources(args, settings, store) -> int:
    from .sources.websearch import brave_key
    counts = store.count_by_source()
    key_map = {"reddit": "reddit", "hn": "hn", "stackexchange": "stackexchange", "github": "github",
               "devto": "devto", "search": "search", "feeds": "feed",
               "bluesky": "bluesky", "appstore": "appstore"}
    for sid, (label, desc) in SOURCES.items():
        on = "on " if sid in settings.sources else "off"
        extra = ""
        if sid == "search":
            extra = f" ({len(settings.web_query_list)} searches per refresh" + ("" if brave_key() else "; no API key yet") + ")"
        if sid == "feeds":
            extra = f" ({len(settings.feed_list)} feeds: {len(settings.feed_presets)} suggested, {len(settings.feeds)} yours)"
        print(f"[{on}] {sid:<13} {label:<15} {counts.get(key_map.get(sid, sid), 0):>6} posts  {desc}{extra}")
    if counts.get("import"):
        print(f"      {'import':<13} {'Imported':<15} {counts['import']:>6} posts")
    print("Change with Settings in the web app, or `sources = [...]` in the settings file.")
    return 0


def cmd_ideas(args, settings, store) -> int:
    _maybe_refresh(args, settings, store)
    ideas = pipeline.filter_ideas(pipeline.load_ideas(settings, store, args.days), category=args.category,
                                  source=args.source, query=args.query, sort_by=args.sort,
                                  hide_flagged=args.hide_flagged, watch_only=args.watch,
                                  rising_only=args.rising, trend=args.trend, branch=args.branch,
                                  sweet_only=args.sweet_spot)[: args.top]
    if args.csv:
        _write(report.ideas_csv(ideas), args.csv)
    if args.md or not args.csv:
        _write(report.ideas_markdown(ideas), args.md)
    return 0


def cmd_branches(args, settings, store) -> int:
    """`wouldpay branches [on|off ID...]`: list business branch packs, or switch some on or off."""
    from . import branches

    packs = settings.all_packs
    if args.action == "stats":
        from . import dashboard

        for r in dashboard.branch_stats(pipeline.load_ideas(settings, store), packs, settings.branches):
            print(f"\n{r['label']} ({'on' if r['on'] else 'off'}): {r['ideas']} ideas, {r['growing']} growing, "
                  f"{r['sweet_spots']} sweet spots, money strength {r['money_strength']}, competitors found "
                  f"{'-' if r['avg_competitors'] is None else r['avg_competitors']}")
            for t in r["top"]:
                print(f"  {t['score']:>3}  {t['label'][:90]}")
            for x in r["pain_map"]:
                print(f"  {x['job']:<26} {'#' * min(x['ideas'], 30)} {x['ideas']}")
        return 0
    if args.action in ("on", "off"):
        unknown = [p for p in args.ids if p not in packs]
        if unknown or not args.ids:
            print(f"Unknown pack(s): {', '.join(unknown) or '(none given)'}. Choose from: {', '.join(packs)}")
            return 1
        on = [p for p in settings.branches if p in packs]
        on = list(dict.fromkeys(on + args.ids)) if args.action == "on" else [p for p in on if p not in args.ids]
        settings.branches = on
        save(settings)
    est = branches.brave_estimate(settings)
    for pid, pack in packs.items():
        mark = "x" if pid in settings.branches else " "
        own = " (yours)" if pid in settings.custom_branches else ""
        print(f"[{mark}] {pid:<14} {pack['label']}{own}: r/{', r/'.join(pack['subreddits'])}")
    print(f"Brave web searches a month (daily refresh): about {est['base']} ready-made/own + "
          f"{sum(est['packs'].values())} for packs + up to {est['watch']} for watching starred ideas = "
          f"{est['total']} (free credit: about {est['free']}).")
    if not settings.general_on:
        print("Note: the general branch (software-ai) is off, so your general per-source searches are skipped"
              + ("; no pack is on, so a refresh collects nothing." if not settings.active_packs else "."))
    print("software-ai is the general branch: while it is on, your per-source searches run too. "
          "Pack searches run once a week. Switch packs with `wouldpay branches on ID` / `off ID`, or in Settings.")
    return 0


def cmd_my_ideas(args, settings, store) -> int:
    """`wouldpay my-ideas`: your own idea notes, and the collected ideas that match them."""
    from .brain import mine

    if args.action == "add":
        n = store.add_my_ideas(mine.split_notes(" ".join(args.items)) or [" ".join(args.items)])
        print(f"Added {n} idea note(s).")
    elif args.action == "import":
        n = sum(store.add_my_ideas(mine.split_notes(Path(f).read_text(encoding="utf-8"))) for f in args.items)
        print(f"Imported {n} idea note(s) (one per block, blocks separated by an empty line).")
    elif args.action == "remove":
        for x in args.items:
            if x.isdigit():
                store.delete_my_idea(int(x))
        print("Removed.")
    notes = store.my_ideas()
    if not notes:
        print("No idea notes yet. Add one: wouldpay my-ideas add \"a booking app for dog groomers\"")
        return 0
    ideas = pipeline.load_ideas(settings, store)
    for n in notes:
        hits = [i for i in ideas if any(m["id"] == n["id"] for m in i.my_matches)]
        print(f"[{n['id']}] {n['text'][:100]}  ({len(hits)} matching idea(s))")
        for i in hits[:5]:
            print(f"     {round(i.total):>3}  {i.label[:90]}  ({i.id})")
    return 0


def cmd_proof(args, settings, store) -> int:
    _maybe_refresh(args, settings, store)
    proofs = pipeline.load_proof(settings, store)
    if args.topic:
        t = args.topic.lower()
        proofs = [p for p in proofs if t in (p.post.title + p.post.text).lower() or t in p.categories]
    proofs = proofs[: args.top]
    if args.csv:
        _write(report.proof_csv(proofs), args.csv)
    if args.md or not args.csv:
        _write(report.proof_markdown(proofs), args.md)
    return 0


def cmd_digest(args, settings, store) -> int:
    _maybe_refresh(args, settings, store)
    ideas, md = pipeline.weekly_digest(settings, store)
    folder = data_dir() / "digests"
    folder.mkdir(exist_ok=True)
    path = folder / f"digest-{time.strftime('%Y-%m-%d')}.md"
    path.write_text(md, encoding="utf-8")
    print(md if not args.quiet else f"Saved {path}")
    if args.notify:
        import shutil
        import subprocess
        if shutil.which("notify-send"):
            top = ideas[0].label[:80] if ideas else "No new ideas this week"
            subprocess.run(["notify-send", "WouldPay: weekly digest", f"Top idea: {top}\n{path}"], check=False)
    return 0


def cmd_analyze(args, settings, store) -> int:
    from .ai import analyze, runner

    ideas = pipeline.load_ideas(settings, store)
    idea = pipeline.find_idea(ideas, args.idea_id) if args.idea_id else (ideas[0] if ideas else None)
    if idea is None:
        print("Idea not found. Run `wouldpay ideas` to see ids.")
        return 1
    provider = args.provider or settings.ai_provider
    try:
        if args.kit:
            print(analyze.validation_kit(idea, settings, store, provider, refresh=args.again))
        else:
            import json
            print(json.dumps(analyze.idea_card(idea, settings, store, provider, refresh=args.again), indent=2))
    except runner.AIError as exc:
        print(f"AI step failed: {exc}")
        return 1
    return 0


def cmd_copy_prompt(args, settings, store) -> int:
    from .ai import prompts
    ideas = pipeline.filter_ideas(pipeline.load_ideas(settings, store), category=args.category)[: args.top]
    _write(prompts.copy_to_ai_prompt(ideas, settings.profile), args.out)
    return 0


def cmd_notebook(args, settings, store) -> int:
    if args.action == "list":
        for row in store.notebook():
            print(f"[{row['status']}] {row['label']}  ({row['idea_id']})")
            if row["note"]:
                print(f"    note: {row['note']}")
        return 0
    if not args.idea_id:
        print("Give an idea id.")
        return 1
    if args.action == "star":
        ideas = pipeline.load_ideas(settings, store)
        idea = pipeline.find_idea(ideas, args.idea_id)
        if not idea:
            print("Idea not found.")
            return 1
        store.star(idea.id, idea.label, idea.posts[0].url, idea.compact())
    elif args.action == "unstar":
        store.unstar(args.idea_id)
    elif args.action == "note":
        store.update_note(args.idea_id, note=args.text, status=args.status)
    print("Saved.")
    return 0


def _find(settings, store, idea_id: str):
    data = pipeline.analyze(settings, store)
    idea = pipeline.find_idea(data.ideas, idea_id)
    return idea, data


def cmd_hide(args, settings, store) -> int:
    idea, _ = _find(settings, store, args.idea_id)
    if idea is None:
        print("Idea not found (it may already be hidden). See `wouldpay hidden`.")
        return 1
    pipeline.hide_idea(store, idea, args.reason or "hidden by you")
    print(f"Hidden: {idea.label[:90]}")
    return 0


def cmd_unhide(args, settings, store) -> int:
    store.unhide_idea(args.idea_id)
    print("It will show in your ideas again (filters and the AI check will not hide it).")
    return 0


def cmd_hidden(args, settings, store) -> int:
    data = pipeline.analyze(settings, store)
    seen = set()
    for h in data.hidden:
        if h["idea_id"] in seen:
            continue
        seen.add(h["idea_id"])
        print(f"[{h['by']:<6}] {h['title'][:80]}  ({h['idea_id']})\n          {h['reason']}")
    print(f"{len(seen)} hidden. Bring one back with `wouldpay unhide ID`.")
    return 0


def cmd_hiring(args, settings, store) -> int:
    data = pipeline.analyze(settings, store)
    for p in data.hiring[: args.top]:
        print(f"- {p.title[:100]}\n  {p.community} · {p.url}")
    if not data.hiring:
        print("No hiring posts in the current time window.")
    return 0


def cmd_check(args, settings, store) -> int:
    from .ai import analyze, runner

    ideas = pipeline.load_ideas(settings, store)[: args.top or settings.ai_check_top]
    if not ideas:
        print("No ideas yet. Run `wouldpay refresh` first.")
        return 1
    print(f"Asking the AI to re-check {len(ideas)} ideas (about 1 to 2 minutes)…")
    try:
        results = analyze.ai_check(ideas, settings, store, args.provider)
    except runner.AIError as exc:
        print(f"AI step failed: {exc}")
        return 1
    not_ideas = [r for r in results if "product idea" not in str(r.get("post_type", "product idea")).lower()]
    print(f"Checked {len(results)}. Hidden as not product ideas: {len(not_ideas)}.")
    for r in not_ideas:
        print(f"  - {r['id']}: {r.get('post_type')} ({r.get('reason', '')})")
    return 0


def cmd_validate(args, settings, store) -> int:
    """`wouldpay validate ID`: competitors from Brave search results and the App Store (saved; --refresh reruns)."""
    import json

    from . import validate

    idea, _ = _find(settings, store, args.idea_id)
    if idea is None:
        print("Idea not found. Run `wouldpay ideas` to see ids.")
        return 1
    result = validate.check_competitors(idea, settings, store, refresh=args.refresh, terms=args.terms)
    print(json.dumps(result, indent=1, ensure_ascii=False) if args.json else validate.table_text(result))
    if args.gaps:
        g = validate.find_gaps(idea, settings, store, refresh=args.refresh)
        if args.json:
            print(json.dumps(g, indent=1, ensure_ascii=False))
        else:
            print("\nGaps (complaints about the top 3 competitors, from search snippets):")
            for n in g["notes"]:
                print("  !", n)
            for c in g["competitors"]:
                print(f"  {c['name']}:")
                for s in c["complaints"] or ["(no complaints found)"]:
                    print(f"    - {s}")
    if args.ai:
        from .ai import runner
        try:
            print("\n" + validate.summarise(idea, settings, store, args.provider, refresh=args.refresh))
        except runner.AIError as exc:
            print(f"AI step failed: {exc}")
            return 1
    return 0


def cmd_brief(args, settings, store) -> int:
    import json

    from . import brief

    idea, _ = _find(settings, store, args.idea_id)
    if idea is None:
        print("Idea not found.")
        return 1
    row = store.get_analysis(idea.id, "card")
    note = next((r["note"] for r in store.notebook() if r["idea_id"] == idea.id), "")
    text = brief.build_brief(idea, settings.profile, json.loads(row["content"]) if row else None, note)
    path = Path(args.out) if args.out else brief.save_brief(idea, text)
    if args.out:
        path.write_text(text, encoding="utf-8")
    print(f"Saved {path}\nStart a project with it, e.g.:  claude \"Read {path} and build the MVP it describes\"")
    return 0


def cmd_search(args, settings, store) -> int:
    total, posts = store.search_posts(args.text, args.top)
    print(f"{total} post(s) mention '{args.text}'.")
    for p in posts:
        print(f"- {p.title[:90]}  ({p.community}, {time.strftime('%Y-%m-%d', time.localtime(p.created_utc))})\n  {p.url}")
    return 0


def cmd_watch(args, settings, store) -> int:
    if args.action == "add" and args.words:
        settings.watch_words = list(dict.fromkeys(settings.watch_words + args.words))
        if args.branch:
            limit = [b.strip() for b in args.branch.split(",") if b.strip()]
            unknown = [b for b in limit if b not in settings.all_packs]
            if unknown:
                print(f"Unknown branch(es): {', '.join(unknown)}. Choose from: {', '.join(settings.all_packs)}")
                return 1
            for word in args.words:
                settings.watch_branches[word] = limit
        save(settings)
    elif args.action == "remove" and args.words:
        settings.watch_words = [w for w in settings.watch_words if w not in args.words]
        for word in args.words:
            settings.watch_branches.pop(word, None)
        save(settings)
    lim = settings.watch_branches or {}
    print("Watch words: " + (", ".join(w + (f" (only in {', '.join(lim[w])})" if lim.get(w) else "")
                                       for w in settings.watch_words) or "(none)"))
    return 0


def cmd_schedule(args, settings, store) -> int:
    from . import schedule

    if args.off:
        print(schedule.disable())
        settings.daily_refresh = False
    elif args.daily:
        try:
            print(schedule.enable(args.daily))
        except ValueError as exc:
            print(exc)
            return 1
        settings.daily_refresh, settings.daily_time = True, args.daily
    else:
        print(f"Daily refresh: {schedule.status()} (time {settings.daily_time})")
        return 0
    save(settings)
    return 0


def cmd_backup(args, settings, store) -> int:
    """`wouldpay backup`: copy the database now (or --list the copies). With FILE: export your own data as JSON."""
    import json

    from . import backup as dbbackup

    if args.list:
        files = dbbackup.list_backups(dbbackup.backup_dir(store))
        if not files:
            print("No database backups yet.")
        for _day, f in files:
            print(f"{f}  {f.stat().st_size / 1e6:.1f} MB")
        return 0
    if not args.file:
        path = dbbackup.backup_now(store)
        if path is None:
            print("No database file to back up.")
            return 1
        print(f"Database backup: {path} ({path.stat().st_size / 1e6:.1f} MB). One a day is kept for 7 days, "
              "plus one a week for 4 weeks.")
        return 0
    out = Path(args.file)
    out.write_text(json.dumps(store.export_user_data(), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Saved {out} (notebook, notes, hidden list, AI answers and imported posts).")
    return 0


def cmd_restore(args, settings, store) -> int:
    import json

    try:
        counts = store.import_user_data(json.loads(Path(args.file).read_text(encoding="utf-8")))
    except (ValueError, OSError) as exc:
        print(f"Could not restore: {exc}")
        return 1
    print("Restored: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    return 0


def _pid_file() -> Path:
    return data_dir() / "ui.pid"


def cmd_ui(args, settings, store) -> int:
    from .ui.app import run_ui

    # Under `wouldpay dev` the watcher owns the pid file, so `wouldpay stop` stops the watcher too.
    own_pid = not os.environ.get("WOULDPAY_DEV")
    if own_pid:
        _pid_file().write_text(str(os.getpid()))
    try:
        run_ui(settings, port=args.port or settings.port, open_browser=not args.no_browser)
    finally:
        if own_pid:
            _pid_file().unlink(missing_ok=True)
    return 0


_WATCH_SKIP_SUFFIXES = (".pyc", "~", ".swp", ".swx", ".tmp")


def _watch_snapshot(root: Path) -> dict[str, int]:
    """Modification times of every source file under root, so new, changed and deleted files all show up."""
    snap: dict[str, int] = {}
    for p in root.rglob("*"):
        if "__pycache__" in p.parts or p.name.startswith(".") or p.name.endswith(_WATCH_SKIP_SUFFIXES):
            continue
        try:
            if p.is_file():
                snap[str(p)] = p.stat().st_mtime_ns
        except OSError:
            pass
    return snap


def _changed_files(old: dict[str, int], new: dict[str, int], root: Path) -> list[str]:
    names = (old.keys() ^ new.keys()) | {k for k in old.keys() & new.keys() if old[k] != new[k]}
    return sorted(str(Path(n).relative_to(root)) for n in names)


def _port_busy(port: int) -> bool:
    import socket

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def cmd_dev(args, settings, store) -> int:
    """Run the web app and restart it whenever a file in the package changes or is added."""
    import subprocess

    port = args.port or settings.port
    if _port_busy(port):
        print(f"Port {port} is already in use (probably the normal web app). Run `wouldpay stop`, then `wouldpay dev` again.")
        return 1

    root = Path(__file__).resolve().parent
    env = {**os.environ, "WOULDPAY_DEV": "1"}
    cmd = [sys.executable, "-m", "wouldpay.cli", "ui", "--port", str(port)]
    open_browser = not args.no_browser
    stopping = False

    def on_term(signum, frame) -> None:
        nonlocal stopping
        stopping = True

    def start() -> subprocess.Popen:
        nonlocal open_browser
        proc = subprocess.Popen(cmd + ([] if open_browser else ["--no-browser"]), env=env)
        open_browser = False
        return proc

    def halt(proc: subprocess.Popen | None) -> None:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    signal.signal(signal.SIGTERM, on_term)
    _pid_file().write_text(str(os.getpid()))
    print(f"Dev mode on http://127.0.0.1:{port}/ . Restarts when anything in {root} changes. Ctrl+C or `wouldpay stop` to quit.")
    snap = _watch_snapshot(root)
    child = start()
    told_exit = False
    try:
        while not stopping:
            time.sleep(0.5)
            if child.poll() is not None and not told_exit:
                print(f"The web app stopped (exit code {child.returncode}). Fix the error and save; it restarts on the next change.")
                told_exit = True
            new = _watch_snapshot(root)
            if new == snap:
                continue
            time.sleep(0.3)  # let editors finish writing (save-as-temp-then-rename, formatters)
            new = _watch_snapshot(root)
            changed = _changed_files(snap, new, root)
            snap = new
            if not changed:
                continue
            shown = ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else "")
            print(f"Changed: {shown}. Restarting the web app...")
            halt(child)
            child = start()
            told_exit = False
    except KeyboardInterrupt:
        pass
    finally:
        halt(child)
        try:
            if _pid_file().read_text().strip() == str(os.getpid()):
                _pid_file().unlink()
        except (OSError, ValueError):
            pass
    return 0


def cmd_stop(args, settings, store) -> int:
    pid_file = _pid_file()
    if not pid_file.exists():
        print("The web app is not running.")
        return 0
    try:
        os.kill(int(pid_file.read_text().strip()), signal.SIGTERM)
        print("Stopped the web app.")
    except (ProcessLookupError, ValueError):
        print("The web app was not running.")
    pid_file.unlink(missing_ok=True)
    return 0


def cmd_mcp(args, settings, store) -> int:
    from .mcp_server import run_server

    run_server(transport=args.transport, port=args.port)
    return 0


def cmd_init_config(args, settings, store) -> int:
    path = config_path()
    if path.exists() and not args.overwrite:
        print(f"Settings already exist at {path} (use --overwrite to reset).")
        return 0
    print(f"Wrote {save(settings)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """All CLI subcommands and their options. Each subcommand stores its handler in `func` (called by main)."""
    p = argparse.ArgumentParser(prog="wouldpay", description="Find software ideas people would pay for.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("refresh", help="download new posts from the sources you picked")
    r.add_argument("--force", action="store_true", help="ignore the cache")
    r.add_argument("--sources", help="comma-separated, e.g. hn,stackexchange,github (default: those ticked in settings)")
    r.add_argument("--notify-watch", action="store_true",
                   help="desktop notification for new posts matching watch words (the daily timer uses this)")
    when = r.add_mutually_exclusive_group()
    when.add_argument("--days", type=int, metavar="N", help="collect exactly the last N days (1 to 365), ignoring the cache")
    when.add_argument("--full", action="store_true",
                   help="collect each source's whole window, not only what is new since the last refresh")
    r.set_defaults(func=cmd_refresh)

    rl = sub.add_parser("refresh-log", help="the last refreshes, with what each source did")
    rl.add_argument("--top", type=int, default=10, help="how many runs to show (10 are kept)")
    rl.add_argument("--details", action="store_true", help="show the per-source table and errors for every run")
    rl.add_argument("--last", action="store_true", help="only the newest run, with its per-source table")
    rl.set_defaults(func=cmd_refresh_log)

    cl = sub.add_parser("clean", help="delete old or unwanted posts to keep the database small, then compact it")
    cl.add_argument("--old", action="store_true", help="posts older than the longest time window (365 days by default)")
    cl.add_argument("--source", choices=["reddit", "hn", "stackexchange", "github", "devto", "bluesky", "appstore",
                                         "search", "feed"], help="every post from one source")
    cl.add_argument("--all-downloaded", action="store_true", help="every downloaded post (imported posts are kept)")
    cl.add_argument("--yes", action="store_true", help="really delete (without it, only says what would go)")
    cl.set_defaults(func=cmd_clean)

    im = sub.add_parser("import", help="import posts from CSV / JSON / text / RSS files (use - for standard input)")
    im.add_argument("files", nargs="+")
    im.add_argument("--label", help="name shown as the community, e.g. 'Indie Hackers'")
    im.add_argument("--branch", metavar="ID", help="business branch the posts belong to, e.g. restaurants")
    im.set_defaults(func=cmd_import)

    so = sub.add_parser("sources", help="list sources, whether they are on, and how many posts each has")
    so.set_defaults(func=cmd_sources)

    i = sub.add_parser("ideas", help="show ranked ideas")
    i.add_argument("--category", help="marketing, automation, sales, ecommerce, finance, developer, operations, or a type")
    i.add_argument("--source", choices=["reddit", "hn", "stackexchange", "github", "devto", "bluesky", "appstore", "search", "feed", "import"])
    i.add_argument("--query", help="only ideas containing this text")
    i.add_argument("--sort", default="score", choices=["score", "ai", "newest", "rising", "growing", "sweet_spot", "demand", "money", "gap", "effort", "reach", "fit"])
    i.add_argument("--watch", action="store_true", help="only ideas that mention a watch word")
    i.add_argument("--rising", action="store_true", help="only rising ideas")
    i.add_argument("--branch", metavar="PACK", help="only ideas tagged with this business branch (see `wouldpay branches`)")
    i.add_argument("--sweet-spot", action="store_true",
                   help="only ideas whose competitor check shows high demand and few or cheap competitors")
    i.add_argument("--trend", choices=["growing", "steady", "fading"],
                   help="only ideas with this 8-week trend (see docs/how-ranking-works.md)")
    i.add_argument("--days", type=int)
    i.add_argument("--top", type=int, default=20)
    i.add_argument("--hide-flagged", action="store_true", help="hide ideas with red flags")
    i.add_argument("--md", help="save Markdown report to this file")
    i.add_argument("--csv", help="save CSV to this file")
    i.add_argument("--refresh", action="store_true", help="download new posts first")
    i.set_defaults(func=cmd_ideas)

    br = sub.add_parser("branches", help="business branch packs (restaurants, salons, trades…): list, on, off")
    br.add_argument("action", nargs="?", default="list", choices=["list", "on", "off", "stats"])
    br.add_argument("ids", nargs="*")
    br.set_defaults(func=cmd_branches)

    mi = sub.add_parser("my-ideas", help="your own idea notes: list, add TEXT, import FILE, remove ID")
    mi.add_argument("action", nargs="?", default="list", choices=["list", "add", "import", "remove"])
    mi.add_argument("items", nargs="*")
    mi.set_defaults(func=cmd_my_ideas)

    pr = sub.add_parser("proof", help="posts with claimed revenue or customers")
    pr.add_argument("--topic")
    pr.add_argument("--top", type=int, default=30)
    pr.add_argument("--md")
    pr.add_argument("--csv")
    pr.add_argument("--refresh", action="store_true")
    pr.set_defaults(func=cmd_proof)

    d = sub.add_parser("digest", help="top 5 ideas from the past 7 days")
    d.add_argument("--notify", action="store_true", help="show a desktop notification")
    d.add_argument("--quiet", action="store_true")
    d.add_argument("--refresh", action="store_true")
    d.set_defaults(func=cmd_digest)

    a = sub.add_parser("analyze", help="AI idea card (or validation kit) for one idea")
    a.add_argument("idea_id", nargs="?")
    a.add_argument("--provider", choices=["claude", "codex", "gemini"])
    a.add_argument("--kit", action="store_true", help="validation kit instead of an idea card")
    a.add_argument("--again", action="store_true", help="ignore the saved answer")
    a.set_defaults(func=cmd_analyze)

    c = sub.add_parser("copy-prompt", help="write a prompt to paste into any AI chat")
    c.add_argument("--category")
    c.add_argument("--top", type=int, default=10)
    c.add_argument("--out")
    c.set_defaults(func=cmd_copy_prompt)

    n = sub.add_parser("notebook", help="your starred ideas")
    n.add_argument("action", choices=["list", "star", "unstar", "note"])
    n.add_argument("idea_id", nargs="?")
    n.add_argument("--text")
    n.add_argument("--status", choices=STATUSES)
    n.set_defaults(func=cmd_notebook)

    h = sub.add_parser("hide", help="hide an idea (it stays hidden after refreshes)")
    h.add_argument("idea_id")
    h.add_argument("--reason")
    h.set_defaults(func=cmd_hide)
    uh = sub.add_parser("unhide", help="show a hidden idea again")
    uh.add_argument("idea_id")
    uh.set_defaults(func=cmd_unhide)
    sub.add_parser("hidden", help="list hidden ideas and why").set_defaults(func=cmd_hidden)
    hi = sub.add_parser("hiring", help="posts where people want to pay someone to build something")
    hi.add_argument("--top", type=int, default=30)
    hi.set_defaults(func=cmd_hiring)
    ck = sub.add_parser("check", help="AI re-checks the top ideas (scores them and hides non-ideas)")
    ck.add_argument("--top", type=int)
    ck.add_argument("--provider", choices=["claude", "codex", "gemini"])
    ck.set_defaults(func=cmd_check)
    va = sub.add_parser("validate", help="check competitors: Brave search results and App Store apps with prices")
    va.add_argument("idea_id")
    va.add_argument("--refresh", action="store_true", help="search again (each check uses 3 Brave searches)")
    va.add_argument("--terms", help='words to search for instead of the idea title, e.g. "invoice reminders"')
    va.add_argument("--json", action="store_true")
    va.add_argument("--ai", action="store_true", help="also summarise with your AI")
    va.add_argument("--gaps", action="store_true", help="also find complaints about the top 3 competitors (6 Brave searches)")
    va.add_argument("--provider", choices=["claude", "codex", "gemini"])
    va.set_defaults(func=cmd_validate)

    b = sub.add_parser("brief", help="write a 'start building' brief for one idea")
    b.add_argument("idea_id")
    b.add_argument("--out")
    b.set_defaults(func=cmd_brief)
    se = sub.add_parser("search", help="search every collected post, not only ideas")
    se.add_argument("text")
    se.add_argument("--top", type=int, default=20)
    se.set_defaults(func=cmd_search)
    w = sub.add_parser("watch", help="watch words: get notified about new posts that mention them")
    w.add_argument("action", choices=["list", "add", "remove"])
    w.add_argument("words", nargs="*")
    w.add_argument("--branch", metavar="IDS", help="with add: only count the words in these branches, e.g. clinics,salons")
    w.set_defaults(func=cmd_watch)
    sc = sub.add_parser("schedule", help="optional automatic daily refresh")
    sc.add_argument("--daily", metavar="HH:MM", help="turn on, e.g. --daily 08:00")
    sc.add_argument("--off", action="store_true")
    sc.set_defaults(func=cmd_schedule)
    bk = sub.add_parser("backup", help="copy the database now (also done after each refresh); "
                        "with FILE: save notebook, notes, hidden list, AI answers and imports as JSON")
    bk.add_argument("file", nargs="?")
    bk.add_argument("--list", action="store_true", help="list the database backups")
    bk.set_defaults(func=cmd_backup)
    rs = sub.add_parser("restore", help="load a backup file")
    rs.add_argument("file")
    rs.set_defaults(func=cmd_restore)

    u = sub.add_parser("ui", help="start the local web app")
    u.add_argument("--port", type=int)
    u.add_argument("--no-browser", action="store_true")
    u.set_defaults(func=cmd_ui)

    dv = sub.add_parser("dev", help="start the web app in dev mode: it restarts when source files change or are added")
    dv.add_argument("--port", type=int)
    dv.add_argument("--no-browser", action="store_true")
    dv.set_defaults(func=cmd_dev)

    s = sub.add_parser("stop", help="stop the local web app")
    s.set_defaults(func=cmd_stop)

    m = sub.add_parser("mcp", help="run the MCP server for Claude Code, Gemini CLI, Codex or ChatGPT")
    m.add_argument("--transport", default="stdio", choices=["stdio", "http"])
    m.add_argument("--port", type=int, default=8766)
    m.set_defaults(func=cmd_mcp)

    ic = sub.add_parser("init-config", help="write an editable settings file")
    ic.add_argument("--overwrite", action="store_true")
    ic.set_defaults(func=cmd_init_config)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load()
    store = Store()
    return args.func(args, settings, store)


if __name__ == "__main__":
    raise SystemExit(main())
