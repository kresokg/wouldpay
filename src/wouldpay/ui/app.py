"""The local web app (NiceGUI). Start with `wouldpay ui` or the desktop shortcut."""

from __future__ import annotations

import json
import os
import statistics
import threading
import time
from dataclasses import dataclass, field

from nicegui import app, run, ui

from .. import __version__, branches, brief, pipeline, report, sysinfo, validate
from .. import schedule as daily
from ..ai import analyze, prompts, runner
from ..brain import trend as trends
from ..config import BRAVE_FREE_SEARCHES, GENERAL_BRANCH, FEED_PRESETS, FILTERS, WEB_PRESETS, LABELS, SOURCES, Settings, keys_path, load, save, save_key
from ..models import Idea, Post, ProofPost
from ..store import STATUSES, Store
from . import theme

CATEGORIES = ["all", "marketing", "automation", "sales", "ecommerce", "finance", "developer", "operations"]
RATING_LABELS = [("demand", "Demand"), ("money", "Money"), ("gap", "Gap"), ("effort", "Ease"), ("reach", "Reach"),
                 ("fit", "Fit")]


@dataclass
class State:
    settings: Settings = field(default_factory=load)
    store: Store = field(default_factory=Store)
    ideas: list[Idea] = field(default_factory=list)
    proofs: list[ProofPost] = field(default_factory=list)
    hidden: list[dict] = field(default_factory=list)
    hiring: list[Post] = field(default_factory=list)
    checking: bool = False
    stamp: tuple | float = -1.0
    refreshing: bool = False
    progress: float = 0.0
    progress_label: str = ""
    progress_full: str = ""
    last_result: str = ""
    last_refresh: float | None = None
    last_live_update: float = 0.0
    cancel: threading.Event | None = None  # set by the Cancel button; the refresh stops before its next request
    refresh_started: float = 0.0
    other: dict | None = None  # a refresh run by another program (daily timer, command line, AI tool)
    cleaning: bool = False  # a clean-up is deleting posts
    done_seq: int = 0  # goes up when a refresh finishes; each open page then shows the "Done · Details" bar
    done_run: dict | None = None  # the report of the refresh that finished last
    mem: sysinfo.Memory | None = None  # refreshed every 5 s by poll()
    db_bytes: int = 0
    post_count: int = 0

    @property
    def busy(self) -> bool:
        """A refresh (here or in another program) or a clean-up is running."""
        return self.refreshing or self.other is not None or self.cleaning

    def __post_init__(self) -> None:
        self.last_refresh = self.store.last_refresh()

    def data(self) -> tuple[list[Idea], list[ProofPost]]:
        stamp = self.store.change_stamp()
        if stamp != self.stamp:
            data = pipeline.analyze(self.settings, self.store)
            self.ideas, self.proofs, self.hidden, self.hiring = data.ideas, data.proofs, data.hidden, data.hiring
            self.stamp = stamp
        return self.ideas, self.proofs

    def changed(self) -> None:
        """Call after hiding, keeping or AI checks so the lists are rebuilt."""
        self.stamp = -1


def hidden_groups() -> list[dict]:
    """One row per hidden idea (a hidden idea can contain several posts)."""
    S.data()
    out: dict[str, dict] = {}
    for h in S.hidden:
        row = out.setdefault(h["idea_id"], {**h, "posts": 0})
        row["posts"] += 1
    return list(out.values())


S = State()


# --------------------------------------------------------------------------- layout
def layout(active: str) -> None:
    """Shared page frame: header (memory, refresh status and progress, theme switch) and the left menu.

    Every page calls this first. A 1-second timer keeps the header in sync with the shared state.
    """
    mode = theme.apply(S.settings.theme)
    drawer_ref: list = []  # the drawer is built after the header; the toggle looks it up on click
    with ui.header().classes("items-center no-wrap px-6 py-3 gap-4"):
        menu_btn = ui.button(icon="menu", on_click=lambda: drawer_ref[0].toggle()).props("flat round")
        menu_btn.tooltip("Show or hide the menu")
        ui.label("◆").classes("text-2xl").style("color:#7c8cff")
        with ui.column().classes("gap-0"):
            ui.label("WouldPay").classes("text-lg font-semibold")
            ui.label("Software ideas people would pay for").classes("text-xs muted")
        ui.space()
        mem = ui.label().classes("text-xs muted gt-sm whitespace-nowrap")
        with mem:
            mem_tip = ui.tooltip("")
        status = ui.label().classes("text-xs muted cursor-pointer truncate min-w-0").style("max-width:360px")
        with status:
            status_tip = ui.tooltip("")
        status.on("click", lambda: show_last_report())
        prog = ui.linear_progress(value=0, show_value=False).props("rounded color=primary").classes("w-32 shrink-0")
        prog.visible = False
        cancel_btn = ui.button("Cancel", icon="close", on_click=lambda: cancel_refresh()) \
            .props("flat dense rounded no-caps color=negative")
        cancel_btn.tooltip("Stop after the current request. Posts downloaded so far are kept.")
        cancel_btn.visible = False
        btn = ui.button("Refresh data", icon="sync", on_click=lambda: refresh_dialog()).props("unelevated rounded no-caps")

        def theme_icon() -> str:
            return "light_mode" if S.settings.theme == "dark" else "dark_mode"

        def flip_theme() -> None:
            S.settings.theme = "light" if S.settings.theme == "dark" else "dark"
            mode.value = S.settings.theme == "dark"
            theme_btn.props(f"icon={theme_icon()}")
            save(S.settings)

        theme_btn = ui.button(icon=theme_icon(), on_click=flip_theme).props("flat round")
        theme_btn.tooltip("Switch between light and dark theme")
        seen = {"done": S.done_seq}

        def tick() -> None:
            """Update the header from shared state: this tab's refresh, one started elsewhere, or the last result."""
            # Cheap: only reads values in memory (no database query, no re-scoring). poll() fills them every 5 s.
            m = S.mem
            mem.visible = m is not None
            if m is not None:
                mem.text = f"RAM: app {sysinfo.mb_text(m.app_mb)} · PC {sysinfo.mb_text(m.free_mb)} free"
                mem.style(f"color:{MEM_COLORS[m.level]}" if m.level != "ok" else "color:inherit")
                mem_tip.text = (f"Database {sysinfo.size_text(S.db_bytes)} · {S.post_count:,} posts · "
                                f"app peak {sysinfo.mb_text(m.peak_mb)}"
                                + (" · The PC is low on memory: close other programs." if m.level != "ok" else ""))
            other = S.other
            prog.visible = S.refreshing or other is not None
            cancel_btn.visible = S.refreshing
            cancel_btn.enabled = not (S.cancel and S.cancel.is_set())
            btn.enabled = not S.busy
            if S.refreshing:
                prog.value = S.progress
                status.text = ("Cancelling after the current request…" if S.cancel and S.cancel.is_set()
                               else S.progress_label)
                status_tip.text = S.progress_full
            elif other is not None:
                done, total, label = _parse_progress(other.get("progress") or "")
                prog.value = done / total if total else 0
                who = TRIGGER_SHORT.get(other.get("trigger", ""), "another window")
                status.text = f"Refreshing ({who})" + (f" · {label[:60]}" if label else " …")
                at = time.strftime("%H:%M", time.localtime(other["started"])) if other.get("started") else "?"
                status_tip.text = (f"Started by {TRIGGER_NAMES.get(other.get('trigger', ''), 'another window')} at {at}. "
                                   "Refresh data is off until it finishes.")
            else:
                last = S.last_refresh
                status.text = S.last_result or (f"Updated {time.strftime('%d %b %H:%M', time.localtime(last))}"
                                                if last else "No data yet. Click Refresh data.")
                status_tip.text = "Click for the report of the last refresh"
            if S.done_seq != seen["done"]:
                seen["done"] = S.done_seq
                if S.done_run:
                    done_bar(S.done_run)
        tick()
        ui.timer(1.0, tick)

    # Quasar hides the drawer below 1024px wide; the header's menu button brings it back as an overlay.
    with ui.left_drawer(value=True).props("width=220 bordered").classes("p-3 gap-1") as drawer:
        drawer_ref.append(drawer)
        for key, label, icon, path in [("ideas", "Ideas", "lightbulb", "/"), ("proof", "What earns", "paid", "/proof"),
                                       ("branches", "Branches", "storefront", "/branches"),
                                       ("notebook", "Notebook", "star", "/notebook"),
                                       ("digest", "Weekly digest", "event_note", "/digest"),
                                       ("import", "Sources & import", "input", "/import"),
                                       ("settings", "Settings", "tune", "/settings")]:
            b = ui.button(label, icon=icon, on_click=lambda p=path: ui.navigate.to(p)).props("flat no-caps align=left")
            b.classes("nav-btn w-full" + (" nav-active" if key == active else ""))
        ui.space()
        ui.label(f"v{__version__} · runs locally").classes("text-xs muted px-2")
    # Place for the "Hidden · Undo" bar (see hide_with_undo).
    ui.context.client.undo_area = ui.element("div").classes("undo-area")


def refresh_dialog() -> None:
    """Let the user tick which sources to collect from for this refresh."""
    from ..sources.websearch import brave_key

    chosen = {sid: sid in S.settings.sources for sid in SOURCES}
    with ui.dialog() as d, ui.card().classes("panel w-[560px] max-w-full p-6 gap-3"):
        ui.label("Collect new posts from").classes("text-lg font-semibold")
        for sid, (label, desc) in SOURCES.items():
            note = ""
            if sid == "search" and not brave_key():
                note = " · needs an API key (Settings)"
            if sid == "feeds" and not S.settings.feed_list:
                note = " · no feeds switched on yet (Sources & import)"
            with ui.row().classes("items-start no-wrap gap-2"):
                ui.checkbox(value=chosen[sid], on_change=lambda e, sid=sid: chosen.__setitem__(sid, e.value))
                with ui.column().classes("gap-0"):
                    ui.label(label).classes("font-medium")
                    ui.label(desc + note).classes("text-xs muted")
        remember = ui.checkbox("Use this selection as my default", value=False)
        ui.separator()
        with ui.row().classes("items-center no-wrap gap-3 w-full"):
            how_far = ui.select(DAY_CHOICES, value=0, label="How far back").props("outlined dense").classes("w-52")
            how_note = ui.label().classes("text-xs muted grow")

        def explain() -> None:
            n = how_far.value or 0
            how_note.text = (f"Collects the last {n} days again, even posts downloaded recently. Takes longer." if n else
                             "Asks only for posts since each source's last download. Once a week a full refresh "
                             "runs by itself, so votes and comments stay up to date.")
        how_far.on_value_change(explain)
        explain()
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=d.close).props("flat no-caps")

            async def go() -> None:
                picked = [sid for sid, on in chosen.items() if on]
                if not picked:
                    ui.notify("Tick at least one source.", type="warning")
                    return
                if remember.value:
                    S.settings.sources = picked
                    save(S.settings)
                d.close()
                await start_refresh(picked, days=how_far.value or None)

            ui.button("Start", icon="play_arrow", on_click=go).props("unelevated rounded no-caps")
    d.open()


async def start_refresh(sources: list[str] | None = None, days: int | None = None) -> None:
    """Run a refresh in a background thread so the page stays responsive, then show its report.

    Only one refresh or clean-up at a time; a refresh already running elsewhere (RefreshBusy) is reported, not raised.
    Uses its own database connection, because SQLite connections cannot be shared between threads.
    """
    if S.refreshing:
        return
    if S.busy:
        ui.notify("Wait for the running refresh or clean-up to finish.", type="warning")
        return
    S.refreshing, S.progress, S.progress_label, S.progress_full, S.last_result = True, 0.0, "Starting…", "", ""
    S.cancel, S.refresh_started = threading.Event(), time.time()

    def progress(i: int, total: int, label: str) -> None:
        S.progress = i / max(total, 1)
        left = pipeline.time_left(S.refresh_started, i, total)
        S.progress_label = label[:60] + ("…" if len(label) > 60 else "") + (f" · {left}" if left else "")
        S.progress_full = f"Step {i} of {total} · {label}" + (f" · {left}" if left else "")

    ui.notify("Refreshing politely in the background. First run takes several minutes.", type="info")
    worker = Store(S.store.path)
    try:
        res = await run.io_bound(pipeline.refresh, S.settings, worker, progress, False, None, None, sources,
                                 days=days, cancel=S.cancel.is_set, trigger="web")
        if res.watch:
            from .. import notify
            title, body = notify.watch_summary(res.watch)
            ui.notify(f"{title}\n{body}", type="info", multi_line=True, timeout=15000)
            notify.send(title, body)
    except pipeline.RefreshBusy as exc:
        ui.notify(str(exc), type="warning", multi_line=True)
        return
    except Exception as exc:  # noqa: BLE001 - show any failure to the user
        ui.notify(f"Refresh failed: {exc}", type="negative", multi_line=True)
    finally:
        worker.db.close()
        S.refreshing = False
        S.stamp = -1
        S.last_refresh = S.store.last_refresh()
    runs = S.store.recent_runs(1)  # the report pipeline.refresh just saved (also for a failed or cancelled run)
    if runs:
        announce(runs[0])


def cancel_refresh() -> None:
    if S.refreshing and S.cancel is not None:
        S.cancel.set()


# --------------------------------------------------------------------------- refresh reports
DAY_CHOICES = {0: "Since last refresh", 7: "Last 7 days", 30: "Last 30 days", 90: "Last 90 days"}
TRIGGER_NAMES = {"web": "the web app", "timer": "the daily timer", "cli": "the command line", "ai": "an AI tool"}
TRIGGER_SHORT = {"web": "web app", "timer": "timer", "cli": "command line", "ai": "AI tool"}
STATUS_TEXT = {"ok": "Done", "warnings": "Done with warnings", "cancelled": "Cancelled", "failed": "Failed"}
MEM_COLORS = {"low": "#f59e0b", "very low": "#ef4444"}


def _parse_progress(text: str) -> tuple[int, int, str]:
    """ "3/40 · Reddit · 2 of 10 · r/saas" (the lock's progress text) -> (3, 40, "Reddit · 2 of 10 · r/saas")."""
    head, _, label = text.partition(" · ")
    done, _, total = head.partition("/")
    try:
        return int(done), int(total), label
    except ValueError:
        return 0, 0, text


def run_summary(r: dict) -> str:
    """One line for the header and the Done bar, e.g. "Done: 120 new posts, 3 warnings"."""
    data = r.get("data") or {}
    status = r.get("status", "")
    head = {"ok": "Done", "warnings": "Done", "cancelled": "Cancelled", "failed": "Refresh failed"}.get(status, "Done")
    if r.get("trigger") not in ("web", None):
        head = f"{TRIGGER_SHORT.get(r['trigger'], 'other').capitalize()} refresh {head.lower()}"
    errors = len(data.get("errors") or [])
    return (f"{head}: {data.get('new', 0):,} new posts, {data.get('posts', 0):,} saved"
            + (f", {errors} warning{'s' if errors != 1 else ''}" if errors else ""))


def announce(r: dict) -> None:
    """A refresh finished: update the header on every open page and show its Done bar."""
    S.done_run = r
    S.last_result = run_summary(r)
    S.done_seq += 1


def done_bar(r: dict) -> None:
    """The "Done · Details" bar at the bottom of the page, for a few seconds."""
    area = getattr(ui.context.client, "undo_area", None)
    if area is None or area.is_deleted:
        ui.notify(run_summary(r))
        return
    area.clear()
    status = r.get("status")
    with area:
        with ui.row().classes("undo-bar items-center gap-3 no-wrap") as bar:
            ui.icon({"ok": "check_circle", "cancelled": "cancel"}.get(status, "warning")) \
                .style(f"color:{'#22c55e' if status == 'ok' else '#f59e0b'}")
            ui.label(run_summary(r)).classes("text-sm")
            ui.button("Details", on_click=lambda: (bar.delete(), report_dialog(r))).props("flat dense no-caps color=primary")
            ui.button(icon="close", on_click=lambda: bar.delete()).props("flat dense round size=sm")
    ui.timer(20.0, lambda: bar.delete() if not bar.is_deleted else None, once=True)


def show_last_report() -> None:
    if S.refreshing or S.other:
        return
    runs = S.store.recent_runs(1)
    if runs:
        report_dialog(runs[0])
    else:
        ui.notify("No refresh report yet. Reports are kept from the next refresh on.")


def _secs(sec: float) -> str:
    sec = float(sec or 0)
    if sec < 60:
        return f"{sec:.0f} s" if sec >= 10 else f"{sec:.1f} s"
    return f"{int(sec // 60)} min {int(sec % 60):02d} s"


def report_dialog(r: dict) -> None:
    """What each source did in one refresh: new and saved posts, requests, cached jobs, errors and time."""
    data = r.get("data") or {}
    sources = data.get("sources") or {}
    keys = ["new", "saved", "requests", "cached", "skipped"]
    rows = []
    for sid, rep in sorted(sources.items(), key=lambda kv: -(kv[1].get("saved") or 0)):
        rows.append({"source": rep.get("label") or LABELS.get(sid, sid), **{k: rep.get(k, 0) for k in keys},
                     "errors": len(rep.get("errors") or []), "time": _secs(rep.get("seconds", 0))})
    if rows:
        rows.append({"source": "Total", **{k: sum(row[k] for row in rows) for k in keys + ["errors"]},
                     "time": _secs(r.get("seconds", 0))})
    cols = [("source", "Source", "left"), ("new", "New", "right"), ("saved", "Saved", "right"),
            ("requests", "Requests", "right"), ("cached", "Cached", "right")]
    if any(row["skipped"] for row in rows):
        cols.append(("skipped", "Skipped", "right"))
    cols += [("errors", "Errors", "right"), ("time", "Time", "right")]
    with ui.dialog() as d, ui.card().classes("panel w-[720px] max-w-full p-6 gap-3"):
        ui.label("Refresh report").classes("text-lg font-semibold")
        when = time.strftime("%d %b %Y %H:%M", time.localtime(r.get("started") or 0))
        ui.label(f"{when} · started by {TRIGGER_NAMES.get(r.get('trigger', ''), 'another window')} · "
                 f"{data.get('mode') or 'refresh'} · took {_secs(r.get('seconds', 0))} · "
                 f"{STATUS_TEXT.get(r.get('status', ''), r.get('status', ''))}").classes("text-sm muted")
        if rows:
            ui.table(columns=[{"name": k, "label": lab, "field": k, "align": al} for k, lab, al in cols],
                     rows=rows, row_key="source").props("dense flat").classes("w-full")
            ui.label("New: posts seen for the first time. Saved: new or updated posts. Cached: skipped because "
                     "they were downloaded recently. Skipped: the source kept failing or was blocked.") \
                .classes("text-xs muted")
        else:
            ui.label("Nothing was downloaded in this run.").classes("muted")
        errors = data.get("errors") or []
        if errors:
            with ui.expansion(f"{len(errors)} warning{'s' if len(errors) != 1 else ''}", icon="warning") \
                    .classes("w-full").props("dense"):
                for e in errors:
                    ui.label(e).classes("text-xs")
        with ui.row().classes("w-full justify-end"):
            ui.button("Close", on_click=d.close).props("flat no-caps")
    d.open()


def poll() -> None:
    """Every 5 s, once for all open pages: memory, database size and whether another program is refreshing."""
    S.mem = sysinfo.memory()
    S.db_bytes = S.store.size_bytes()
    S.post_count = S.store.count_posts()
    running = S.store.refresh_running()
    other = running if running and not S.refreshing and running.get("pid") != os.getpid() else None
    if S.other is not None and other is None:  # the timer / command line refresh just finished
        S.stamp = -1
        S.last_refresh = S.store.last_refresh()
        runs = S.store.recent_runs(1)
        if runs:
            announce(runs[0])
    S.other = other


def hide_with_undo(ideas: list[Idea], after=None, reason: str = "") -> None:
    """Hide one or more ideas, then offer Undo for a few seconds."""
    for idea in ideas:
        pipeline.hide_idea(S.store, idea, reason or "hidden by you")
    S.changed()
    if after:
        after()
    area = getattr(ui.context.client, "undo_area", None)
    if area is None:
        ui.notify(f"Hidden {len(ideas)} idea(s). Find them in Notebook → Hidden.")
        return
    area.clear()
    with area:
        with ui.row().classes("undo-bar items-center gap-3 no-wrap") as bar:
            ui.icon("visibility_off")
            ui.label(f"Hidden: {ideas[0].label[:60]}" if len(ideas) == 1 else f"Hidden {len(ideas)} ideas").classes("text-sm")

            def undo() -> None:
                for idea in ideas:
                    S.store.unhide_idea(idea.id)
                S.changed()
                bar.delete()
                if after:
                    after()
                ui.notify("Restored.", type="positive")

            ui.button("Undo", on_click=undo).props("flat dense no-caps color=primary")
    ui.timer(8.0, lambda: bar.delete() if not bar.is_deleted else None, once=True)


def start_brief(idea: Idea) -> None:
    row = S.store.get_analysis(idea.id, "card")
    card = json.loads(row["content"]) if row else None
    note = next((r["note"] for r in S.store.notebook() if r["idea_id"] == idea.id), "")
    text = brief.build_brief(idea, S.settings.profile, card, note)
    path = brief.save_brief(idea, text)
    ui.download.content(text, path.name)
    with ui.dialog() as d, ui.card().classes("panel w-[860px] max-w-full p-6 gap-3"):
        with ui.row().classes("w-full items-center"):
            ui.label("Start building brief").classes("text-lg font-semibold")
            ui.space()
            ui.button(icon="content_copy", on_click=lambda: copy_text(text, "Brief copied.")).props("flat round")
            ui.button(icon="close", on_click=d.close).props("flat round")
        ui.label(f"Saved to {path} and downloaded. To start the project in Claude Code, open a new folder and run:").classes("text-sm muted")
        cmd = f'claude "Read {path} and build the MVP it describes. Ask me before adding anything else."'
        with ui.row().classes("w-full items-center no-wrap gap-2"):
            ui.code(cmd, language="bash").classes("grow min-w-0").style("white-space: pre-wrap; word-break: break-all")
            ui.button(icon="content_copy", on_click=lambda: copy_text(cmd, "Command copied.")).props("flat round")
        if not card:
            ui.label("Tip: run the AI card first for a sharper brief (product, price and MVP from the AI).").classes("text-xs muted")
        ui.markdown(text).classes("md-body")
    d.open()


async def run_ai_check(after=None) -> None:
    """Ask the chosen AI CLI to rate the top N ideas, in a background thread. Calls `after` when done.

    Ideas the AI says are not product ideas get hidden (see Notebook → Hidden). Needs Claude Code, Codex or Gemini.
    """
    if S.checking:
        ui.notify("The AI check is already running.")
        return
    if S.settings.ai_provider == "copy":
        ui.notify("The AI check needs Claude Code, Codex or Gemini CLI (choose one in Settings).", type="warning")
        return
    ideas, _ = S.data()
    todo = ideas[: S.settings.ai_check_top]
    if not todo:
        ui.notify("No ideas to check yet.", type="warning")
        return
    S.checking = True
    n = ui.notification(f"AI is checking the top {len(todo)} ideas (about 1 to 2 minutes)…", spinner=True, timeout=None)
    try:
        results = await run.io_bound(analyze.ai_check, todo, S.settings, Store(S.store.path))
    except runner.AIError as exc:
        ui.notify(str(exc), type="negative", multi_line=True)
        return
    finally:
        S.checking = False
        n.dismiss()
    S.changed()
    not_ideas = sum(1 for r in results if "product idea" not in str(r.get("post_type", "product idea")).lower())
    ui.notify(f"Checked {len(results)} ideas. {not_ideas} were not product ideas and are now in Notebook → Hidden. "
              "Sort by “AI score” to see the AI's ranking.", type="positive", multi_line=True, timeout=10000)
    if after:
        after()


# --------------------------------------------------------------------------- small widgets
def chip(text: str, kind: str = "") -> None:
    ui.label(text).classes(f"chip {('chip-' + kind) if kind else ''}")


def score_ring(score: float) -> None:
    color = theme.score_color(score)
    ui.html(f'<div class="score-ring" style="background: conic-gradient({color} {score * 3.6}deg, var(--line) 0deg);">'
            f'<div class="score-ring" style="width:46px;height:46px;background:var(--panel)">{score:.0f}</div></div>')


MONEY_KIND = {"verified": "green", "listed": "blue", "paid": "orange", "claimed": ""}
MONEY_HELP = {"verified": "Revenue verified by TrustMRR from the startup's payment provider (a similar product)",
              "listed": "A competitor's listed price (Check competitors) or a paid App Store app",
              "paid": "Someone posted a budget to get this built (Upwork job found through web search)",
              "claimed": "A founder's own post claiming revenue (not verified)"}


def pricing_block(p: dict, market: dict | None = None) -> None:
    """Price suggestion (and demand vs supply) from the saved competitor check."""
    if not p and not market:
        return
    with ui.column().classes("panel p-3 w-full gap-1"):
        ui.label("Price suggestion").classes("text-xs muted uppercase")
        if p.get("most_charge"):
            ui.label(p["most_charge"][0].upper() + p["most_charge"][1:]).classes("text-sm font-medium")
        if p.get("tiers"):
            with ui.row().classes("gap-2"):
                for t in p["tiers"]:
                    chip(f"{t['name']} ${t['usd_month']}/mo", "blue")
        for k in ("apps", "built_for"):
            if p.get(k):
                ui.label(p[k][0].upper() + p[k][1:]).classes("text-xs muted")
        if not p.get("most_charge"):
            ui.label("Not enough monthly prices found yet (run Check competitors).").classes("text-xs muted")
        if market:
            ui.label(f"Demand {market['demand']}/5 vs supply {market['supply']}/5"
                     + (" · 🎯 sweet spot: high demand, few or cheap competitors" if market.get("sweet_spot")
                        else " · crowded" if market.get("label") == "Crowded" else "")).classes("text-sm")
        ui.label("Tiers: Starter = 25th percentile, Pro = median, Business = 75th percentile of competitors' monthly "
                 "prices, rounded to common price points.").classes("text-xs muted")


def branch_select(label: str, value: str = ""):
    """A drop-down of every business branch (built-in and yours), with "No branch" first."""
    opts = {"": "No branch", **{pid: p["label"] for pid, p in S.settings.all_packs.items()}}
    return ui.select(opts, value=value if value in opts else "", label=label).props("outlined dense").classes("w-60")


def money_badge(e, short: bool = False) -> None:
    """One piece of money proof, coloured by trust level."""
    from ..brain.money import LEVEL_NAMES

    text = f"$ {LEVEL_NAMES[e.level]}" + ("" if short else f": {e.label}")
    with ui.row().classes(f"chip {('chip-' + MONEY_KIND[e.level]) if MONEY_KIND[e.level] else ''} "
                          "items-center no-wrap") as r:
        if e.url and not short:
            ui.link(text, e.url, new_tab=True).classes("text-xs").style("color:inherit")
        else:
            ui.label(text if not short else f"{text} · {e.label[:40]}")
    r.tooltip(MONEY_HELP[e.level])


TREND_KIND = {trends.GROWING: "green", trends.STEADY: "blue", trends.FADING: ""}


def trend_badge(idea: Idea) -> None:
    """Tiny 8-week sparkline plus the Growing / Steady / Fading label (nothing for too few dated posts)."""
    if not idea.trend:
        return
    with ui.row().classes(f"chip {('chip-' + TREND_KIND[idea.trend]) if TREND_KIND.get(idea.trend) else ''} "
                          "items-center no-wrap gap-1") as r:
        ui.html(trends.sparkline_svg(idea.weekly, 48, 14))
        ui.label(idea.trend)
    r.tooltip("Posts per week, last 8 weeks (oldest first): " + " · ".join(map(str, idea.weekly))
              + ". Growing / Fading compare the last 2 weeks with the 4 before.")


def rating_bars(idea: Idea) -> None:
    r = idea.ratings.as_dict()
    with ui.grid(columns=3).classes("w-full gap-x-4 gap-y-2"):
        for key, label in RATING_LABELS:
            rough = key in idea.ratings.rough
            with ui.column().classes("gap-1"):
                with ui.row().classes("w-full justify-between items-center"):
                    ui.label(label + (" ~" if rough else "")).classes("text-xs muted")
                    ui.label(f"{r[key]}/5").classes("text-xs")
                ui.html(f'<div class="bar"><div style="width:{r[key] * 20}%"></div></div>').classes("w-full")


# --------------------------------------------------------------------------- dialogs
async def show_card(idea: Idea, provider: str | None = None, again: bool = False) -> None:
    provider = provider or S.settings.ai_provider
    if provider == "copy":
        await copy_prompt([idea])
        return
    n = ui.notification(f"Asking {runner.PROVIDER_NAMES.get(provider, provider)}…", spinner=True, timeout=None)
    try:
        card = await run.io_bound(analyze.idea_card, idea, S.settings, Store(S.store.path), provider, again)
    except runner.AIError as exc:
        n.dismiss()
        ui.notify(str(exc), type="negative", multi_line=True)
        return
    n.dismiss()
    details_dialog(idea, card=card)


async def show_kit(idea: Idea) -> None:
    provider = S.settings.ai_provider
    if provider == "copy":
        await copy_text(prompts.validation_kit_prompt(idea, S.settings.profile), "Validation kit prompt copied.")
        return
    n = ui.notification("Writing the validation kit…", spinner=True, timeout=None)
    try:
        kit = await run.io_bound(analyze.validation_kit, idea, S.settings, Store(S.store.path), provider)
    except runner.AIError as exc:
        n.dismiss()
        ui.notify(str(exc), type="negative", multi_line=True)
        return
    n.dismiss()
    with ui.dialog() as d, ui.card().classes("panel w-[860px] max-w-full p-6"):
        with ui.row().classes("w-full items-center"):
            ui.label("Validation kit").classes("text-lg font-semibold")
            ui.space()
            ui.button(icon="content_copy", on_click=lambda: copy_text(kit, "Copied.")).props("flat round")
            ui.button(icon="download", on_click=lambda: ui.download.content(kit, f"validation-kit-{idea.id.split(':')[-1]}.md")).props("flat round")
            ui.button(icon="close", on_click=d.close).props("flat round")
        ui.markdown(kit).classes("md-body")
    d.open()


async def show_competitors(idea: Idea, refresh: bool = False) -> None:
    """The competitor check: saved results open instantly; a first check or Refresh runs 3 Brave searches and one
    App Store search in the background."""
    result = None if refresh else validate.cached(S.store, idea.id)
    if result is None:
        n = ui.notification("Checking competitors (search results and App Store only)…", spinner=True, timeout=None)
        try:
            result = await run.io_bound(validate.check_competitors, idea, S.settings, Store(S.store.path), True)
        except Exception as exc:  # noqa: BLE001 - shown to the user, never crashes the page
            n.dismiss()
            ui.notify(f"Competitor check failed: {exc}", type="negative", multi_line=True)
            return
        n.dismiss()
        S.changed()
    with ui.dialog() as d, ui.card().classes("panel w-[960px] max-w-full p-6 gap-3"):
        with ui.row().classes("w-full items-center"):
            ui.label("Competitors").classes("text-lg font-semibold")
            ui.label(f"searched: “{result.get('terms', '')}” · "
                     + time.strftime("%d %b %Y %H:%M", time.localtime(result.get("checked_at") or 0))).classes("text-xs muted")
            ui.space()
            ui.button("Refresh", icon="refresh", on_click=lambda: (d.close(), show_competitors(idea, True))) \
                .props("flat rounded no-caps").tooltip("Search again (3 Brave searches)")
            ui.button(icon="close", on_click=d.close).props("flat round")
        for note in result.get("notes", []):
            ui.label(note).classes("text-sm").style("color:var(--warn)")
        if result.get("competitors"):
            ui.label("On the web (names and prices from search snippets; the sites were not visited)") \
                .classes("text-xs muted uppercase")
            ui.table(columns=[{"name": "name", "label": "Name", "field": "name", "align": "left"},
                              {"name": "kind", "label": "Kind", "field": "kind", "align": "left"},
                              {"name": "prices", "label": "Price hints", "field": "prices", "align": "left"},
                              {"name": "domain", "label": "Site", "field": "domain", "align": "left"}],
                     rows=[{**c, "prices": ", ".join(c["prices"]) or "–"} for c in result["competitors"]],
                     row_key="domain").props("dense flat").classes("w-full") \
                .add_slot("body-cell-domain", '<q-td :props="props"><a :href="props.row.url" target="_blank" '
                                              'rel="noopener">{{ props.value }}</a></q-td>')
        if result.get("apps"):
            ui.label("App Store").classes("text-xs muted uppercase")
            ui.table(columns=[{"name": "name", "label": "App", "field": "name", "align": "left"},
                              {"name": "price_text", "label": "Price", "field": "price_text", "align": "left"},
                              {"name": "ratings", "label": "Ratings", "field": "ratings", "align": "right"},
                              {"name": "rating", "label": "★", "field": "rating", "align": "right"},
                              {"name": "genre", "label": "Genre", "field": "genre", "align": "left"}],
                     rows=result["apps"], row_key="url").props("dense flat").classes("w-full") \
                .add_slot("body-cell-name", '<q-td :props="props"><a :href="props.row.url" target="_blank" '
                                            'rel="noopener">{{ props.value }}</a></q-td>')
        if not result.get("competitors") and not result.get("apps"):
            ui.label("No competitors found. That can mean a gap, or that the idea's words were too vague.").classes("muted")
        from ..brain import pricing as pricingmod
        pricing_block(pricingmod.suggest(result))
        summary = ui.markdown("").classes("md-body w-full")
        row = S.store.get_analysis(idea.id, validate.AI_KIND)
        if row and not refresh:
            summary.content = row["content"]

        async def ai_summary() -> None:
            provider = S.settings.ai_provider
            if provider == "copy":
                await copy_text(validate.summary_prompt(idea, result), "Prompt copied. Paste it into any AI chat.")
                return
            n = ui.notification("Asking your AI…", spinner=True, timeout=None)
            try:
                summary.content = await run.io_bound(validate.summarise, idea, S.settings, Store(S.store.path),
                                                     provider, True)
            except runner.AIError as exc:
                ui.notify(str(exc), type="negative", multi_line=True)
            finally:
                n.dismiss()

        gaps_box = ui.column().classes("w-full gap-2")

        def show_gaps(g: dict) -> None:
            gaps_box.clear()
            with gaps_box:
                ui.label("Gaps: what people say the top competitors lack (from search snippets)") \
                    .classes("text-xs muted uppercase")
                for note in g.get("notes", []):
                    ui.label(note).classes("text-sm").style("color:var(--warn)")
                for c in g.get("competitors", []):
                    ui.label(c["name"]).classes("text-sm font-medium")
                    for s in c["complaints"] or ["No complaints found in the snippets."]:
                        ui.label("• " + s).classes("text-sm muted")

        async def gaps(again: bool = False) -> None:
            n = ui.notification("Looking for complaints about the top 3 competitors…", spinner=True, timeout=None)
            try:
                g = await run.io_bound(validate.find_gaps, idea, S.settings, Store(S.store.path), again)
            except Exception as exc:  # noqa: BLE001 - shown to the user
                ui.notify(f"Gap finder failed: {exc}", type="negative")
                return
            finally:
                n.dismiss()
            show_gaps(g)

        saved_gaps = S.store.get_analysis(idea.id, validate.GAPS_KIND)
        if saved_gaps:
            show_gaps(json.loads(saved_gaps["content"]))
        with ui.row().classes("gap-2"):
            ui.button("Summarise with AI", icon="auto_awesome", on_click=ai_summary).props("outline rounded no-caps")
            ui.button("Find gaps" if not saved_gaps else "Find gaps again", icon="manage_search",
                      on_click=lambda: gaps(bool(saved_gaps))).props("outline rounded no-caps") \
                .tooltip("Complaints about the top 3 competitors: 6 Brave searches, search snippets only")
            ui.label("Find gaps uses 6 Brave searches.").classes("text-xs muted self-center")
    d.open()


async def copy_text(text: str, message: str) -> None:
    ui.clipboard.write(text)
    ui.notify(message, type="positive")


async def copy_prompt(ideas: list[Idea]) -> None:
    text = prompts.copy_to_ai_prompt(ideas, S.settings.profile)
    ui.clipboard.write(text)
    ui.notify(f"Prompt with {len(ideas)} idea(s) copied. Paste it into ChatGPT, Gemini or Claude.", type="positive")


def details_dialog(idea: Idea, card: dict | None = None, on_change=None) -> None:
    """Full view of one idea: the saved AI card (if any), why it ranks, buyers, competitors and red flags,
    plus actions such as the validation kit, the build brief and hiding it.
    """
    if card is None:
        row = S.store.get_analysis(idea.id, "card")
        card = json.loads(row["content"]) if row else None
    with ui.dialog() as d, ui.card().classes("panel w-[920px] max-w-full p-6 gap-4"):
        with ui.row().classes("w-full items-start no-wrap gap-4"):
            score_ring(idea.total)
            with ui.column().classes("gap-1 grow"):
                ui.label(idea.label).classes("text-lg font-semibold")
                with ui.row().classes("gap-2"):
                    chip(idea.idea_type, "blue")
                    chip(idea.opportunity_type)
                    for c in idea.categories[:3]:
                        chip(c)
                    trend_badge(idea)
            ui.button(icon="close", on_click=d.close).props("flat round")
        if card:
            with ui.column().classes("panel p-4 w-full gap-2"):
                with ui.row().classes("items-center gap-2"):
                    ui.icon("auto_awesome").style("color:#9b6dff")
                    ui.label("AI idea card").classes("font-semibold")
                    v = str(card.get("verdict", ""))
                    chip(v, "green" if v.startswith("pursue") else ("red" if v.startswith("skip") else "blue"))
                for key, label in [("problem", "Problem"), ("who_has_it", "Who has it"), ("who_pays", "Who pays"),
                                   ("product", "Product"), ("price_guess", "Price guess"),
                                   ("weekend_mvp", "Weekend MVP"), ("competitors", "Competitors"),
                                   ("verdict_reason", "Why")]:
                    if card.get(key):
                        with ui.row().classes("no-wrap gap-3"):
                            ui.label(label).classes("text-xs muted w-28 shrink-0 pt-1")
                            ui.label(str(card[key])).classes("text-sm")
                if card.get("money_quote"):
                    with ui.row().classes("no-wrap gap-3"):
                        ui.label("Money quote").classes("text-xs muted w-28 shrink-0 pt-1")
                        ui.label(f"“{card['money_quote']}”").classes("text-sm")
                if card.get("money_note"):
                    ui.label(card["money_note"]).classes("text-xs muted")
        if idea.ai_ratings:
            ai_vs_rules(idea)
        else:
            rating_bars(idea)
            ui.label("~ = rough rule-based guess. Use the AI card or “AI check” for a proper judgement.").classes("text-xs muted")
        with ui.row().classes("w-full gap-6"):
            with ui.column().classes("grow basis-0 gap-1"):
                ui.label("Why it ranks").classes("text-xs muted uppercase")
                for r in idea.reasons[:7]:
                    ui.label("• " + r).classes("text-sm")
                if idea.buyers:
                    ui.label("Likely buyers").classes("text-xs muted uppercase mt-3")
                    ui.label(", ".join(idea.buyers) + (f" ({idea.business_size})" if idea.business_size else "")).classes("text-sm")
                if idea.workaround:
                    ui.label("Workarounds today").classes("text-xs muted uppercase mt-3")
                    ui.label(", ".join(idea.workaround)).classes("text-sm")
            with ui.column().classes("grow basis-0 gap-1"):
                if idea.price_anchors:
                    ui.label("Price anchors").classes("text-xs muted uppercase")
                    for a in idea.price_anchors[:3]:
                        ui.label(f"“{a}”").classes("text-sm")
                if idea.competitors:
                    ui.label("Competitors named").classes("text-xs muted uppercase mt-3")
                    for tool, complaints in list(idea.competitors.items())[:6]:
                        ui.label(tool + (f": “{complaints[0][:120]}”" if complaints else "")).classes("text-sm")
                if idea.red_flags:
                    ui.label("Red flags").classes("text-xs muted uppercase mt-3")
                    with ui.row().classes("gap-2"):
                        for f in idea.red_flags:
                            chip(f, "red")
        pricing_block(idea.pricing, idea.market)
        if idea.money_proof:
            ui.label("Money proof (strongest first)").classes("text-xs muted uppercase")
            with ui.row().classes("gap-2"):
                for e in idea.money_proof:
                    money_badge(e)
            ui.label("Verified = TrustMRR (payment provider data) · Listed price = competitor price or paid app · "
                     "Paid to build = posted budget · Claimed = founder's own post. Verified counts most in the Money "
                     "rating, Claimed least.").classes("text-xs muted")
        ui.label(f"Posts ({len(idea.posts)})").classes("text-xs muted uppercase")
        for p in idea.posts[:8]:
            with ui.column().classes("panel p-3 w-full gap-1"):
                ui.link(p.title, p.url, new_tab=True).classes("text-sm font-medium")
                ui.label(f"{p.community} · {p.score} points · {p.num_comments} comments"
                         + (f" · {p.metoo} 'me too'" if p.metoo else "")).classes("text-xs muted")
                if p.text:
                    ui.label(" ".join(p.text.split())[:400]).classes("text-sm muted")
        with ui.row().classes("gap-2"):
            ui.button("AI idea card" if not card else "Ask AI again", icon="auto_awesome",
                      on_click=lambda: (d.close(), show_card(idea, again=bool(card)))).props("unelevated rounded no-caps")
            ui.button("Validation kit", icon="checklist", on_click=lambda: show_kit(idea)).props("outline rounded no-caps")
            ui.button("Check competitors", icon="storefront",
                      on_click=lambda: show_competitors(idea)).props("outline rounded no-caps")
            ui.button("Copy to AI", icon="content_copy", on_click=lambda: copy_prompt([idea])).props("outline rounded no-caps")
            ui.button("Start building brief", icon="rocket_launch", on_click=lambda: start_brief(idea)).props("outline rounded no-caps")
            ui.button("Hide", icon="visibility_off",
                      on_click=lambda: (d.close(), hide_with_undo([idea], on_change))).props("flat rounded no-caps")
            star_button(idea)
    d.open()


def ai_vs_rules(idea: Idea) -> None:
    """Rule ratings and AI ratings side by side."""
    r = idea.ratings.as_dict()
    a = idea.ai_ratings or {}
    with ui.column().classes("w-full gap-1"):
        with ui.row().classes("items-center gap-3"):
            ui.label(f"AI score {idea.ai_total:.0f}").classes("font-semibold").style("color:var(--ai-score)")
            ui.label(f"rules {idea.total:.0f}").classes("text-sm muted")
        with ui.grid(columns=3).classes("gap-x-10 gap-y-1"):
            for key, label in RATING_LABELS:
                with ui.row().classes("items-center no-wrap gap-2"):
                    ui.label(label).classes("text-xs muted w-14")
                    ui.label(f"rules {r[key]} · AI {a.get(key, '–')}").classes("text-xs")


def star_button(idea: Idea) -> None:
    starred = idea.id in S.store.starred_ids()

    def toggle(b) -> None:
        if idea.id in S.store.starred_ids():
            S.store.unstar(idea.id)
            b.props("icon=star_border")
            ui.notify("Removed from notebook")
        else:
            S.store.star(idea.id, idea.label, idea.posts[0].url, idea.compact())
            b.props("icon=star")
            ui.notify("Saved to notebook", type="positive")

    b = ui.button(icon="star" if starred else "star_border").props("flat round color=warning")
    b.on_click(lambda: toggle(b))
    b.tooltip("Save to notebook")


def idea_card(idea: Idea, on_change=None) -> None:
    """One idea in a list: score ring, chips, rating bars, top reasons and the main action buttons."""
    with ui.column().classes("idea-card p-5 gap-3 w-full"):
        with ui.row().classes("w-full items-start no-wrap gap-4"):
            with ui.column().classes("items-center gap-1 shrink-0"):
                score_ring(idea.total)
                if idea.ai_total is not None:
                    ui.label(f"AI {idea.ai_total:.0f}").classes("chip chip-ai").tooltip(
                        "Score from the AI's own ratings (the ring is the quick rule score)")
            with ui.column().classes("gap-1 grow min-w-0"):
                ui.label(idea.label).classes("font-semibold leading-snug cursor-pointer").on(
                    "click", lambda: details_dialog(idea, on_change=on_change))
                with ui.row().classes("gap-2"):
                    chip(idea.idea_type, "blue")
                    chip(idea.opportunity_type)
                    for c in idea.categories[:2]:
                        chip(c)
                    chip(" + ".join(dict.fromkeys(LABELS.get(s, s) for s in idea.sources)))
                    if len(idea.posts) > 1:
                        chip(f"{len(idea.posts)} posts")
                    if idea.rising:
                        chip(f"🔥 rising · {idea.recent_posts} this week", "orange")
                    trend_badge(idea)
                    if idea.market.get("sweet_spot"):
                        chip("🎯 sweet spot", "green")
                    if idea.my_matches:
                        chip("💡 matches your idea: " + idea.my_matches[0]["text"][:40], "green")
                    packs = S.settings.all_packs
                    for b in idea.branches[:2]:
                        chip("🏷 " + packs.get(b, {}).get("label", b), "blue")
                    for w in idea.watch_hits[:3]:
                        chip(f"👁 {w}", "green")
            star_button(idea)
            ui.button(icon="close", on_click=lambda: hide_with_undo([idea], on_change)).props(
                "flat round dense size=sm").tooltip("Hide this idea (you can undo or find it in Notebook → Hidden)")
        rating_bars(idea)
        if idea.reasons:
            ui.label(" · ".join(idea.reasons[:4])).classes("text-xs muted")
        if idea.red_flags or idea.money_proof:
            with ui.row().classes("gap-2"):
                for f in idea.red_flags[:2]:
                    chip("⚠ " + f, "red")
                if idea.money_proof:
                    money_badge(idea.money_proof[0], short=True)
        with ui.row().classes("gap-1"):
            ui.button("Details", icon="open_in_full", on_click=lambda: details_dialog(idea, on_change=on_change)).props("flat dense rounded no-caps")
            ui.button("AI card", icon="auto_awesome", on_click=lambda: show_card(idea)).props("flat dense rounded no-caps")
            ui.button("Competitors", icon="storefront", on_click=lambda: show_competitors(idea)) \
                .props("flat dense rounded no-caps").tooltip("Check competitors: 3 Brave searches and the App Store "
                                                             "(saved, so opening it again is free)")
            ui.button("Copy to AI", icon="content_copy", on_click=lambda: copy_prompt([idea])).props("flat dense rounded no-caps")
            ui.button("Open post", icon="north_east",
                      on_click=lambda: ui.navigate.to(idea.posts[0].url, new_tab=True)).props("flat dense rounded no-caps")


# --------------------------------------------------------------------------- pages
@ui.page("/")
def ideas_page() -> None:
    """Main page: ranked ideas with search, filters and sorting, plus summary stats at the top."""
    layout("ideas")
    f = {"category": "all", "source": "all", "query": "", "sort": "score", "hide": False, "limit": 30,
         "watch": False, "rising": False, "all_posts": False, "trend": "all",
         "branch": "all", "sweet": False}

    with ui.column().classes("w-full max-w-7xl mx-auto p-6 gap-5"):
        stats = ui.row().classes("w-full gap-4")
        with ui.column().classes("w-full panel p-3 gap-2"):
            with ui.row().classes("w-full items-center gap-3"):
                ui.input(placeholder="Search ideas…", on_change=lambda e: (f.update(query=e.value or ""), body.refresh())) \
                    .props("outlined dense clearable debounce=300").classes("w-64").props("prepend-icon=search")
                ui.select(CATEGORIES, value="all", label="Category",
                          on_change=lambda e: (f.update(category=e.value), body.refresh())).props("outlined dense").classes("w-40")
                ui.select({"all": "All sources", **{k: v for k, v in LABELS.items()}}, value="all", label="Source",
                          on_change=lambda e: (f.update(source=e.value), body.refresh())).props("outlined dense").classes("w-44")
                ui.select({"score": "Best overall", "newest": "Newest added", "ai": "AI score", "rising": "Rising", "growing": "Growing (8 weeks)",
                           "sweet_spot": "Sweet spot (demand vs supply)",
                           "money": "Money",
                           "strong_money": "Strong money only", "demand": "Demand",
                           "gap": "Competition gap", "effort": "Easiest to build", "reach": "Reach", "fit": "Fit with you"},
                          value="score", label="Sort by",
                          on_change=lambda e: (f.update(sort=e.value), body.refresh())).props("outlined dense").classes("w-44")
                ui.select({"all": "All branches", **{pid: p["label"] for pid, p in S.settings.all_packs.items()}},
                          value="all", label="Branch",
                          on_change=lambda e: (f.update(branch=e.value), body.refresh())).props("outlined dense").classes("w-48") \
                    .tooltip("Business branch packs (Settings → Business branches). Ideas are tagged by their words.")
                ui.select({"all": "Any trend", "growing": "Growing", "steady": "Steady", "fading": "Fading"},
                          value="all", label="Trend",
                          on_change=lambda e: (f.update(trend=e.value), body.refresh())).props("outlined dense").classes("w-36")
                ui.space()
                ui.button(f"AI check top {S.settings.ai_check_top}", icon="auto_awesome",
                          on_click=lambda: run_ai_check(body.refresh)).props("unelevated rounded no-caps").tooltip(
                    "The AI re-scores the top ideas in one request and hides ones that are not product ideas")
                with ui.button(icon="ios_share").props("flat round"):
                    with ui.menu():
                        ui.menu_item("Download Markdown", on_click=lambda: ui.download.content(
                            report.ideas_markdown(current()), "ideas.md"))
                        ui.menu_item("Download CSV", on_click=lambda: ui.download.content(report.ideas_csv(current()), "ideas.csv"))
                        ui.menu_item("Copy top 10 to AI", on_click=lambda: copy_prompt(current()[:10]))
            with ui.row().classes("w-full items-center gap-4"):
                ui.switch("Hide red flags", on_change=lambda e: (f.update(hide=e.value), body.refresh()))
                ui.switch("Rising only", on_change=lambda e: (f.update(rising=e.value), body.refresh()))
                ui.switch("Sweet spots only", on_change=lambda e: (f.update(sweet=e.value), body.refresh())).tooltip(
                    "Ideas whose competitor check shows high demand and few or cheap competitors")
                ui.switch("Watch words only", on_change=lambda e: (f.update(watch=e.value), body.refresh())).tooltip(
                    "Watch words are set in Settings")
                ui.switch("Include all posts", on_change=lambda e: (f.update(all_posts=e.value), body.refresh())).tooltip(
                    "Search also every collected post, not only the ones that became ideas")
                ui.space()
                hide_all_btn = ui.button("Hide all shown", icon="visibility_off", on_click=lambda: confirm_hide_all()) \
                    .props("flat dense rounded no-caps")

        def filtered() -> bool:
            return f["category"] != "all" or f["source"] != "all" or bool(f["query"]) or f["watch"] or f["rising"] \
                or f["sort"] == "strong_money" or f["trend"] != "all" \
                or f["branch"] != "all" or f["sweet"]

        def current() -> list[Idea]:
            ideas, _ = S.data()
            return pipeline.filter_ideas(ideas, category=f["category"], source=f["source"], query=f["query"],
                                         sort_by=f["sort"], hide_flagged=f["hide"], watch_only=f["watch"],
                                         rising_only=f["rising"], trend=f["trend"],
                                         branch=f["branch"], sweet_only=f["sweet"])

        def confirm_hide_all() -> None:
            shown = current()
            if not shown:
                return
            with ui.dialog() as d, ui.card().classes("panel p-6 gap-3"):
                ui.label(f"Hide all {len(shown)} ideas shown?").classes("text-lg font-semibold")
                ui.label("They stay hidden after refreshes. You can bring them back from Notebook → Hidden.").classes("text-sm muted")
                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button("Cancel", on_click=d.close).props("flat no-caps")
                    ui.button("Hide them", icon="visibility_off",
                              on_click=lambda: (d.close(), hide_with_undo(shown, body.refresh, "hidden with Hide all shown"))) \
                        .props("unelevated rounded no-caps")
            d.open()

        @ui.refreshable
        def body() -> None:
            """The stats row and the idea list for the current filters; refreshed whenever a filter changes."""
            ideas, proofs = S.data()
            shown = current()
            hide_all_btn.visible = filtered() and bool(shown)
            stats.clear()
            with stats:
                for value, label, path in [(len(ideas), "ideas found", None), (S.store.count_posts(), "posts analysed", None),
                                           (sum(1 for i in ideas if i.ratings.money >= pipeline.STRONG_MONEY), "strong money signals", None),
                                           (sum(1 for i in ideas if i.rising), "rising this week", None),
                                           (sum(1 for i in ideas if i.trend == trends.GROWING), "growing (8 weeks)", None),
                                           (len(hidden_groups()), "hidden (see Notebook)", "/notebook?tab=hidden")]:
                    with ui.column().classes("stat gap-0 grow" + (" cursor-pointer" if path else "")) as c:
                        ui.label(f"{value:,}").classes("text-2xl font-semibold")
                        ui.label(label).classes("text-xs muted")
                    if path:
                        c.on("click", lambda p=path: ui.navigate.to(p))
            if not ideas:
                with ui.column().classes("panel p-10 w-full items-center gap-3"):
                    ui.icon("travel_explore").classes("text-5xl").style("color:#7c8cff")
                    ui.label("No ideas yet").classes("text-lg font-semibold")
                    ui.label("Click “Refresh data” to collect public posts from the sources you pick. "
                             "The first run takes a few minutes because requests are spaced out politely.").classes("muted text-center max-w-lg")
                return
            if f["all_posts"] and f["query"].strip():
                total, posts = S.store.search_posts(f["query"], 50)
                with ui.column().classes("panel p-4 w-full gap-2"):
                    ui.label(f"{total:,} collected post{'s' if total != 1 else ''} mention “{f['query']}” "
                             f"(matching ideas: {len(shown)}, shown below)").classes("font-semibold")
                    for p in posts[:15]:
                        with ui.row().classes("w-full items-center no-wrap gap-2"):
                            ui.link(p.title[:110], p.url, new_tab=True).classes("text-sm grow")
                            ui.label(f"{LABELS.get(p.source, p.source)} · {time.strftime('%d %b %Y', time.localtime(p.created_utc))}").classes("text-xs muted shrink-0")
                    if total > 15:
                        ui.label(f"…and {total - 15} more. Use `wouldpay search` for the full list.").classes("text-xs muted")
            if not shown:
                ui.label("No ideas match these filters.").classes("muted")
            with ui.grid().classes("w-full gap-4 grid-cols-1 xl:grid-cols-2"):
                for idea in shown[: f["limit"]]:
                    idea_card(idea, body.refresh)
            if len(shown) > f["limit"]:
                ui.button(f"Show more ({len(shown) - f['limit']} left)",
                          on_click=lambda: (f.update(limit=f["limit"] + 30), body.refresh())).props("flat no-caps").classes("self-center")

        seen = {"stamp": (S.last_refresh or 0, S.store.count_posts())}
        body()

        def live_update() -> None:
            # While a refresh runs (here or in another program), re-score at most every 60 s, so the
            # re-scoring doesn't slow the download down; otherwise only when new data arrived.
            if (S.refreshing or S.other) and time.monotonic() - S.last_live_update < LIVE_UPDATE_SECONDS:
                return
            stamp = (S.last_refresh or 0, S.store.count_posts())
            if stamp != seen["stamp"]:
                S.last_live_update = time.monotonic()
                seen["stamp"] = stamp
                body.refresh()

        ui.timer(5.0, live_update)


LIVE_UPDATE_SECONDS = 60


def _ago(ts: float) -> str:
    days = int((time.time() - ts) / 86400)
    if days < 1:
        return "today"
    if days < 60:
        return f"{days}d ago"
    return time.strftime("%b %Y", time.localtime(ts))


def proof_summary(proofs: list[ProofPost]) -> list[dict]:
    """One entry per category: how many claims, the median $/month and the strongest claim."""
    by_cat: dict[str, list[ProofPost]] = {}
    for p in proofs:
        for c in p.categories or ["general"]:
            by_cat.setdefault(c, []).append(p)
    out = []
    for cat, items in by_cat.items():
        monthly = [p.monthly_usd for p in items if p.monthly_usd]
        top = max(items, key=lambda p: (p.monthly_usd or 0, p.customers or 0))
        out.append({"category": cat, "count": len(items), "median": statistics.median(monthly) if monthly else None,
                    "with_monthly": len(monthly), "top": top})
    out.sort(key=lambda x: (x["count"], x["median"] or 0), reverse=True)
    return out


@ui.page("/proof")
def proof_page() -> None:
    """"What earns": founders' revenue, customer and sale claims (unverified), with filters and summary stats."""
    layout("proof")
    f = {"query": "", "category": "all", "source": "all", "min": 0.0}
    with ui.column().classes("w-full max-w-7xl mx-auto p-6 gap-4"):
        ui.label("What is earning").classes("text-2xl font-semibold")
        ui.label("Founders' posts with revenue, paying customers or a sale. These are claims people posted; "
                 "they are not verified.").classes("muted")
        _, proofs = S.data()
        if not proofs:
            with ui.column().classes("panel p-10 w-full items-center gap-3"):
                ui.icon("paid").classes("text-5xl").style("color:#7c8cff")
                ui.label("No revenue claims yet").classes("text-lg font-semibold")
                ui.label("Click “Refresh data” to collect posts. Founders' revenue and customer posts show up here.") \
                    .classes("muted text-center max-w-lg")
            return

        monthly_all = [p.monthly_usd for p in proofs if p.monthly_usd]
        folded = sum(len(p.duplicates) for p in proofs)
        with ui.row().classes("w-full gap-4"):
            for value, label in [(f"{len(proofs):,}", "revenue stories"),
                                 (f"{len(monthly_all):,}", "with a monthly figure"),
                                 (f"${statistics.median(monthly_all):,.0f}" if monthly_all else "–", "median per month"),
                                 (f"{sum(1 for p in proofs if p.sold):,}", "sold or acquired"),
                                 (f"{folded:,}", "cross-posts merged")]:
                with ui.column().classes("stat gap-0 grow"):
                    ui.label(value).classes("text-2xl font-semibold")
                    ui.label(label).classes("text-xs muted")

        ui.label("By category").classes("text-xs muted uppercase mt-2")
        with ui.grid().classes("w-full gap-3").style("grid-template-columns: repeat(auto-fill, minmax(230px, 1fr))"):
            for entry in proof_summary(proofs):
                with ui.column().classes("panel p-3 gap-1 cursor-pointer") as card:
                    with ui.row().classes("w-full items-baseline justify-between"):
                        ui.label(entry["category"].capitalize()).classes("font-semibold")
                        ui.label(f"{entry['count']} {'story' if entry['count'] == 1 else 'stories'}").classes("text-xs muted")
                    ui.label(f"median ${entry['median']:,.0f}/mo" + (f" ({entry['with_monthly']} with a figure)"
                                                                     if entry["with_monthly"] < entry["count"] else "")
                             if entry["median"] is not None else "no monthly figures").classes("text-sm")
                    top = entry["top"]
                    ui.label("Top: " + top.headline.replace(" (claimed): ", ": ", 1)[:80]).classes("text-xs muted")
                card.on("click", lambda c=entry["category"]: cat_select.set_value(c))

        cats = sorted({c for p in proofs for c in (p.categories or ["general"])})
        sources = sorted({c for p in proofs for c in p.communities})

        def shown() -> list[ProofPost]:
            q = f["query"].strip().lower()
            out = []
            for p in proofs:
                if f["category"] != "all" and f["category"] not in (p.categories or ["general"]):
                    continue
                if f["source"] != "all" and f["source"] not in p.communities:
                    continue
                if f["min"] and (p.monthly_usd or 0) < f["min"]:
                    continue
                if q and q not in f"{p.claim} {p.post.title} {p.post.text} {' '.join(p.categories)}".lower():
                    continue
                out.append(p)
            return out

        def to_row(n: int, p: ProofPost) -> dict:
            return {"rank": n, "claim": p.claim, "monthly": p.monthly_usd or 0,
                    "monthly_label": f"${p.monthly_usd:,.0f}" if p.monthly_usd else "",
                    "customers": p.customers or 0, "customers_label": f"{p.customers:,}" if p.customers else "",
                    "title": p.headline.split(": ", 1)[-1], "cats": ", ".join(p.categories),
                    "source": p.post.community, "also": len(p.communities) - 1,
                    "also_in": "Also posted in " + ", ".join(p.communities[1:]) if len(p.communities) > 1 else "",
                    "posted": p.post.created_utc, "posted_label": _ago(p.post.created_utc), "url": p.post.url}

        def refresh() -> None:
            items = shown()
            table.rows = [to_row(n, p) for n, p in enumerate(items)]
            table.update()
            count.set_text(f"Showing {len(items):,} of {len(proofs):,}")

        with ui.column().classes("w-full panel p-3 gap-2"):
            with ui.row().classes("w-full items-center gap-3"):
                ui.input(placeholder="Search claims…", on_change=lambda e: (f.update(query=e.value or ""), refresh())) \
                    .props("outlined dense clearable debounce=300 prepend-icon=search").classes("w-64")
                cat_select = ui.select(["all", *cats], value="all", label="Category",
                                       on_change=lambda e: (f.update(category=e.value or "all"), refresh())) \
                    .props("outlined dense").classes("w-40")
                ui.select({"all": "All sources", **{c: c for c in sources}}, value="all", label="Source",
                          on_change=lambda e: (f.update(source=e.value or "all"), refresh())).props("outlined dense").classes("w-44")
                ui.number("Min $ per month", value=None, min=0, step=100,
                          on_change=lambda e: (f.update(min=float(e.value or 0)), refresh())) \
                    .props("outlined dense clearable debounce=300").classes("w-40")
                ui.space()
                count = ui.label("").classes("text-sm muted")
                with ui.button(icon="ios_share").props("flat round"):
                    with ui.menu():
                        ui.menu_item("Download Markdown", on_click=lambda: ui.download.content(
                            report.proof_markdown(shown()), "proof.md"))
                        ui.menu_item("Download CSV", on_click=lambda: ui.download.content(
                            report.proof_csv(shown()), "proof.csv"))

        cols = [{"name": "claim", "label": "Claim", "field": "rank", "align": "left", "sortable": True},
                {"name": "monthly", "label": "≈ per month", "field": "monthly", "align": "right", "sortable": True},
                {"name": "customers", "label": "Customers", "field": "customers", "align": "right", "sortable": True},
                {"name": "title", "label": "Product post", "field": "title", "align": "left"},
                {"name": "cats", "label": "Categories", "field": "cats", "align": "left", "sortable": True},
                {"name": "source", "label": "Source", "field": "source", "align": "left", "sortable": True},
                {"name": "posted", "label": "Posted", "field": "posted", "align": "left", "sortable": True}]
        table = ui.table(columns=cols, rows=[], row_key="url", pagination=25).classes("w-full panel").props("flat")
        table.add_slot("body-cell-claim", '<q-td :props="props">{{ props.row.claim }}</q-td>')
        table.add_slot("body-cell-monthly", '<q-td :props="props">{{ props.row.monthly_label }}</q-td>')
        table.add_slot("body-cell-customers", '<q-td :props="props">{{ props.row.customers_label }}</q-td>')
        table.add_slot("body-cell-title", '<q-td :props="props" style="white-space: normal; min-width: 260px; max-width: 420px">'
                       '<a :href="props.row.url" target="_blank">{{ props.value }}</a></q-td>')
        table.add_slot("body-cell-source", '<q-td :props="props">{{ props.value }}'
                       '<span v-if="props.row.also" class="chip" style="margin-left:6px" :title="props.row.also_in">'
                       '+{{ props.row.also }}</span></q-td>')
        table.add_slot("body-cell-posted", '<q-td :props="props">{{ props.row.posted_label }}</q-td>')
        refresh()


@ui.page("/branches")
def branches_page() -> None:
    """Branch dashboard: business branches side by side, each with its pain map."""
    from .. import dashboard

    layout("branches")
    ideas, _ = S.data()
    rows = dashboard.branch_stats(ideas, S.settings.all_packs, S.settings.branches)
    with ui.column().classes("w-full max-w-7xl mx-auto p-6 gap-5"):
        ui.label("Branches").classes("text-2xl font-semibold")
        ui.label("Business branches side by side: branches that are on, and any branch with tagged ideas. Money "
                 "strength is the average of each idea's strongest money proof (Claimed 1, Paid to build 1.5, Listed "
                 "price 2, Verified 3). Competitors found comes from ideas with a saved competitor check. The pain map "
                 "groups a branch's ideas by the job they are about.").classes("text-sm muted")
        if not rows:
            ui.label("No branch has ideas yet. Switch branches on in Settings → Business branches.").classes("muted")
        with ui.grid().classes("w-full gap-4 grid-cols-1 lg:grid-cols-2"):
            for r in rows:
                with ui.column().classes("idea-card p-5 gap-2 w-full"):
                    with ui.row().classes("w-full items-center"):
                        ui.label(r["label"]).classes("font-semibold grow")
                        chip("on" if r["on"] else "off", "green" if r["on"] else "")
                    with ui.row().classes("w-full gap-3"):
                        for value, label in [(r["ideas"], "ideas"), (r["growing"], "growing"),
                                             (r["sweet_spots"], "sweet spots"),
                                             (f"{r['money_strength']:.1f}", "money strength (0–3)"),
                                             ("–" if r["avg_competitors"] is None else r["avg_competitors"],
                                              f"competitors found (avg of {r['checked']})")]:
                            with ui.column().classes("stat gap-0 grow"):
                                ui.label(str(value)).classes("text-lg font-semibold")
                                ui.label(label).classes("text-xs muted")
                    lv = r["money_levels"]
                    ui.label(f"Money proof: {lv['verified']} verified · {lv['listed']} listed price · {lv['paid']} paid "
                             f"to build · {lv['claimed']} claimed").classes("text-xs muted")
                    if r["top"]:
                        ui.label("Top ideas").classes("text-xs muted uppercase")
                        for t in r["top"]:
                            with ui.row().classes("w-full no-wrap gap-2"):
                                ui.label(str(t["score"])).classes("chip chip-blue shrink-0")
                                ui.label(t["label"][:110]).classes("text-sm")
                    if r["pain_map"]:
                        ui.label("Pain map").classes("text-xs muted uppercase")
                        top = max(x["ideas"] for x in r["pain_map"])
                        for x in r["pain_map"]:
                            with ui.row().classes("w-full items-center no-wrap gap-2") as row:
                                ui.label(x["job"]).classes("text-xs w-40 shrink-0")
                                ui.html(f'<div class="bar"><div style="width:{x["ideas"] / top * 100:.0f}%">'
                                        "</div></div>").classes("grow min-w-0")
                                ui.label(str(x["ideas"])).classes("text-xs")
                            row.tooltip(" · ".join(x["examples"]))


@ui.page("/notebook")
def notebook_page(tab: str = "starred") -> None:
    layout("notebook")
    with ui.column().classes("w-full max-w-5xl mx-auto p-6 gap-4"):
        ui.label("Notebook").classes("text-2xl font-semibold")
        ideas, _ = S.data()
        groups = hidden_groups()
        with ui.tabs().classes("w-full").props("align=left no-caps active-color=primary indicator-color=primary") as tabs:
            t_star = ui.tab("starred", label=f"Starred ({len(S.store.notebook())})", icon="star")
            t_hidden = ui.tab("hidden", label=f"Hidden ({len(groups)})", icon="visibility_off")
            t_hiring = ui.tab("hiring", label=f"Paying to get it built ({len(S.hiring)})", icon="work")
            t_mine = ui.tab("mine", label=f"Your ideas ({len(S.store.my_ideas())})", icon="lightbulb")
        with ui.tab_panels(tabs, value=tab if tab in ("starred", "hidden", "hiring", "mine") else "starred").classes("w-full bg-transparent"):
            with ui.tab_panel(t_mine).classes("p-0 gap-3"):
                my_ideas_panel(ideas)
            with ui.tab_panel(t_star).classes("p-0 gap-4"):
                starred_panel(ideas)
            with ui.tab_panel(t_hidden).classes("p-0 gap-3"):
                hidden_panel()
            with ui.tab_panel(t_hiring).classes("p-0 gap-3"):
                hiring_panel()


def my_ideas_panel(ideas: list[Idea]) -> None:
    """Notebook tab: your own idea notes, with the collected ideas that match each one."""
    from ..brain import mine

    ui.label("Ideas you have yourself, kept only on this computer and included in backups. New posts that match one "
             "get a 💡 chip on the Ideas page (and an alert after a refresh). One idea per block; separate blocks "
             "with an empty line.").classes("muted")
    area = ui.textarea(placeholder="A booking app for dog groomers that cuts no-shows\n\nAuto-reports for small "
                                   "agencies from GA4").props("outlined autogrow").classes("w-full")

    def refresh_list() -> None:
        S.changed()
        listing.refresh()

    def add() -> None:
        n = S.store.add_my_ideas(mine.split_notes(area.value or ""))
        area.value = ""
        refresh_list()
        ui.notify(f"Added {n} idea(s).", type="positive" if n else "warning")

    async def on_upload(e) -> None:
        text = (await e.file.read()).decode("utf-8", "replace")
        n = S.store.add_my_ideas(mine.split_notes(text))
        refresh_list()
        ui.notify(f"Imported {n} idea(s) from {e.file.name}.", type="positive" if n else "warning")

    with ui.row().classes("gap-2 items-center"):
        ui.button("Add", icon="add", on_click=add).props("unelevated rounded no-caps")
        ui.upload(on_upload=on_upload, auto_upload=True, label="or import a .txt / .md file") \
            .props('accept=".txt,.md" flat bordered dense').classes("w-80")

    @ui.refreshable
    def listing() -> None:
        current, _ = S.data()
        for n in S.store.my_ideas():
            hits = [i for i in current if any(m["id"] == n["id"] for m in i.my_matches)]
            with ui.column().classes("panel p-4 w-full gap-1"):
                with ui.row().classes("w-full items-start no-wrap gap-2"):
                    ui.label(n["text"]).classes("text-sm grow")
                    chip(f"{len(hits)} matching", "green" if hits else "")
                    ui.button(icon="delete_outline", on_click=lambda nid=n["id"]: (S.store.delete_my_idea(nid),
                                                                                    refresh_list())) \
                        .props("flat round dense size=sm").tooltip("Delete this note")
                for i in hits[:5]:
                    ui.label(f"{round(i.total)} · {i.label[:110]}").classes("text-xs muted cursor-pointer") \
                        .on("click", lambda i=i: details_dialog(i))

    listing()


def starred_panel(ideas: list[Idea]) -> None:
    """Notebook tab: starred ideas with status and notes (saved on change). Ticking 2 to 4 ideas enables Compare."""
    ui.label("Ideas you starred. Also shared with the Claude Code, Gemini and Codex plugins. "
             "Tick 2 or 3 to compare them.").classes("muted")
    rows = S.store.notebook()
    if not rows:
        ui.label("Nothing starred yet. Use the ☆ on an idea.").classes("muted")
        return
    picked: dict[str, Idea] = {}
    compare_btn = ui.button("Compare", icon="compare_arrows", on_click=lambda: compare_dialog(list(picked.values()))) \
        .props("unelevated rounded no-caps")
    compare_btn.enabled = False

    def pick(idea: Idea, on: bool) -> None:
        if on:
            picked[idea.id] = idea
        else:
            picked.pop(idea.id, None)
        compare_btn.enabled = 2 <= len(picked) <= 4
        compare_btn.text = f"Compare ({len(picked)})"

    for row in rows:
        idea = pipeline.find_idea(ideas, row["idea_id"])
        with ui.column().classes("idea-card p-5 gap-3 w-full"):
            with ui.row().classes("w-full items-center gap-3 no-wrap"):
                if idea:
                    ui.checkbox(on_change=lambda e, i=idea: pick(i, e.value)).tooltip("Tick to compare")
                ui.link(row["label"], row["link"], new_tab=True).classes("font-semibold grow")
                ui.select(STATUSES, value=row["status"],
                          on_change=lambda e, i=row["idea_id"]: S.store.update_note(i, status=e.value)) \
                    .props("outlined dense").classes("w-36")
                ui.button(icon="delete_outline",
                          on_click=lambda i=row["idea_id"]: (S.store.unstar(i), ui.navigate.reload())).props("flat round")
            check = validate.cached(S.store, row["idea_id"]) or {}
            if check.get("new_since_last"):
                when = time.strftime("%d %b", time.localtime(check.get("previous_check") or 0))
                chip(f"🏁 {len(check['new_since_last'])} new competitor(s) since {when}: "
                     + ", ".join(check["new_since_last"][:3]), "orange")
            elif check:
                ui.label("Competitors checked " + time.strftime("%d %b %Y", time.localtime(check.get("checked_at") or 0))
                         + "; re-checked monthly while starred.").classes("text-xs muted")
            ui.textarea("Notes", value=row["note"]).props("outlined autogrow").classes("w-full").on(
                "blur", lambda e, i=row["idea_id"]: S.store.update_note(i, note=e.sender.value))
            with ui.row().classes("gap-2"):
                if idea:
                    ui.button("Details", icon="open_in_full", on_click=lambda i=idea: details_dialog(i)).props("flat dense rounded no-caps")
                    ui.button("Validation kit", icon="checklist", on_click=lambda i=idea: show_kit(i)).props("flat dense rounded no-caps")
                    ui.button("Start building brief", icon="rocket_launch", on_click=lambda i=idea: start_brief(i)).props("flat dense rounded no-caps")
                else:
                    ui.label("Posts for this idea are older than the current time window, or the idea is hidden.").classes("text-xs muted")


def compare_dialog(chosen: list[Idea]) -> None:
    """Side-by-side table of the chosen ideas: rule and AI scores, ratings, buyers, competitors, red flags and proof."""
    if len(chosen) < 2:
        return

    def cell(text: str) -> None:
        ui.label(text).classes("text-sm")

    with ui.dialog() as d, ui.card().classes("panel w-[1100px] max-w-full p-6 gap-3"):
        with ui.row().classes("w-full items-center"):
            ui.label("Compare ideas").classes("text-lg font-semibold")
            ui.space()
            ui.button(icon="close", on_click=d.close).props("flat round")
        with ui.grid(columns=len(chosen) + 1).classes("w-full gap-x-4 gap-y-2 items-start"):
            ui.label("")
            for i in chosen:
                ui.label(i.label[:90]).classes("font-semibold text-sm")
            rows = [("Score", lambda i: f"{i.total:.0f}" + (f" · AI {i.ai_total:.0f}" if i.ai_total is not None else ""))]
            rows += [(label, (lambda k: lambda i: f"{i.ratings.as_dict()[k]}/5"
                              + (f" · AI {i.ai_ratings.get(k, '–')}" if i.ai_ratings else ""))(key))
                     for key, label in RATING_LABELS]
            rows += [("Type", lambda i: f"{i.idea_type} · {i.opportunity_type}"),
                     ("Buyers", lambda i: ", ".join(i.buyers) or "–"),
                     ("Price mentions", lambda i: " | ".join(a[:80] for a in i.price_anchors[:2]) or "–"),
                     ("Competitors", lambda i: ", ".join(list(i.competitors)[:5]) or "–"),
                     ("Workarounds", lambda i: ", ".join(i.workaround) or "–"),
                     ("Red flags", lambda i: ", ".join(i.red_flags) or "none"),
                     ("Posts", lambda i: f"{len(i.posts)}" + (f" · {i.recent_posts} this week" if i.recent_posts else "")),
                     ("Proof", lambda i: i.proof[0].headline[:90] if i.proof else "–")]
            for label, fn in rows:
                ui.label(label).classes("text-xs muted uppercase pt-1")
                for i in chosen:
                    cell(fn(i))
    d.open()


def hidden_panel() -> None:
    """Notebook tab listing hidden ideas (by you, a noise filter or the AI) with bulk "Show again" and delete.

    Ideas hidden by a filter come back by marking their posts as kept, since the filter would hide them again.
    """
    ui.label("Ideas hidden by you, by a noise filter or by the AI check. They stay hidden after refreshes. "
             "“Show again” brings one back for good.").classes("muted")
    groups = hidden_groups()
    if not groups:
        ui.label("Nothing hidden.").classes("muted")
        return
    by_names = {"you": "you", "filter": "filter", "ai": "AI"}
    counts: dict[str, int] = {}
    for g in groups:
        counts[by_names.get(g["by"], g["by"])] = counts.get(by_names.get(g["by"], g["by"]), 0) + 1
    ui.label("Hidden by " + ", ".join(f"{k}: {v}" for k, v in counts.items())).classes("text-sm")
    flt = {"by": "all"}
    picked: set[str] = set()

    def restore(g: dict) -> None:
        S.store.unhide_idea(g["idea_id"]) if g["by"] != "filter" else S.store.keep([g["uid"]], g["idea_id"], g["title"])

    def show_picked() -> None:
        chosen = [g for g in hidden_groups() if g["idea_id"] in picked]
        for g in chosen:
            restore(g)
        picked.clear()
        S.changed()
        listing.refresh()
        ui.notify(f"{len(chosen)} idea(s) will show in Ideas again.", type="positive")

    def delete_picked() -> None:
        chosen = [g for g in hidden_groups() if g["idea_id"] in picked]
        if not chosen:
            return
        with ui.dialog() as d, ui.card().classes("panel p-6 gap-3"):
            ui.label(f"Delete {len(chosen)} hidden idea(s) for good?").classes("text-lg font-semibold")
            ui.label("Their posts are removed and will not come back after a refresh. This cannot be undone.") \
                .classes("text-sm muted")
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("Cancel", on_click=d.close).props("flat rounded no-caps")
                ui.button("Delete", icon="delete_outline", on_click=lambda: (d.close(), do_delete(chosen))) \
                    .props("unelevated rounded no-caps color=negative")
        d.open()

    def do_delete(chosen: list[dict]) -> None:
        for g in chosen:
            uids = [h["uid"] for h in S.hidden if h["idea_id"] == g["idea_id"]] or [g["uid"]]
            S.store.delete_hidden(uids, g["idea_id"], g["title"])
        picked.clear()
        S.changed()
        listing.refresh()
        ui.notify(f"Deleted {len(chosen)} idea(s).", type="positive")

    @ui.refreshable
    def listing() -> None:
        """The hidden ideas for the current "hidden by" filter (first 300), with check boxes for bulk actions."""
        shown = [g for g in hidden_groups()[:300] if flt["by"] == "all" or g["by"] == flt["by"]]
        picked.intersection_update(g["idea_id"] for g in shown)
        boxes: dict[str, ui.checkbox] = {}
        syncing = {"on": False}

        with ui.row().classes("w-full items-center gap-3"):
            all_box = ui.checkbox("Check all").props("dense")
            count = ui.label().classes("text-sm muted")
            ui.space()
            bulk_btn = ui.button("Show again", icon="visibility", on_click=show_picked) \
                .props("unelevated rounded no-caps")
            del_btn = ui.button("Delete", icon="delete_outline", on_click=delete_picked) \
                .props("outline rounded no-caps color=negative")

        def update_bar() -> None:
            n = len(picked)
            count.text = f"{n} of {len(shown)} checked" if n else ""
            bulk_btn.text = f"Show again ({n})" if n else "Show again"
            bulk_btn.enabled = n > 0
            del_btn.text = f"Delete ({n})" if n else "Delete"
            del_btn.enabled = n > 0
            syncing["on"] = True
            all_box.value = None if 0 < n < len(shown) else (n > 0 and n == len(shown))
            syncing["on"] = False

        def pick(idea_id: str, on: bool) -> None:
            if syncing["on"]:
                return
            (picked.add if on else picked.discard)(idea_id)
            update_bar()

        def pick_all(e) -> None:
            if syncing["on"] or e.value is None:
                return
            syncing["on"] = True
            for idea_id, box in boxes.items():
                box.value = bool(e.value)
            syncing["on"] = False
            if e.value:
                picked.update(boxes)
            else:
                picked.clear()
            update_bar()

        all_box.on_value_change(pick_all)
        all_box.enabled = bool(shown)

        for g in shown:
            with ui.row().classes("panel p-3 w-full items-center no-wrap gap-3"):
                boxes[g["idea_id"]] = ui.checkbox(value=g["idea_id"] in picked,
                                                  on_change=lambda e, i=g["idea_id"]: pick(i, e.value)).props("dense")
                chip(by_names.get(g["by"], g["by"]), "red" if g["by"] == "ai" else ("blue" if g["by"] == "filter" else ""))
                with ui.column().classes("gap-0 grow min-w-0"):
                    ui.link(g["title"][:120], g["url"], new_tab=True).classes("text-sm font-medium")
                    ui.label(f"{g['reason']} · {LABELS.get(g['source'], g['source'])}"
                             + (f" · {g['posts']} posts" if g["posts"] > 1 else "")).classes("text-xs muted")

                def show_again(g=g) -> None:
                    restore(g)
                    picked.discard(g["idea_id"])
                    S.changed()
                    listing.refresh()
                    ui.notify("It will show in Ideas again.", type="positive")

                ui.button("Show again", icon="visibility", on_click=show_again).props("flat dense rounded no-caps")
        update_bar()

    ui.toggle({"all": "All", "you": "By you", "filter": "By filters", "ai": "By AI"}, value="all",
              on_change=lambda e: (flt.update(by=e.value), listing.refresh())).props("no-caps rounded")
    listing()


def hiring_panel() -> None:
    ui.label("People who want to pay someone to build software. A strong money signal: if several want the same "
             "thing, it may be a product.").classes("muted")
    S.data()
    if not S.hiring:
        ui.label("No hiring posts in the current time window.").classes("muted")
    for p in S.hiring[:200]:
        with ui.column().classes("panel p-3 w-full gap-1"):
            ui.link(p.title[:140], p.url, new_tab=True).classes("text-sm font-medium")
            ui.label(f"{p.community} · {time.strftime('%d %b %Y', time.localtime(p.created_utc))}").classes("text-xs muted")
            if p.text:
                ui.label(" ".join(p.text.split())[:300]).classes("text-sm muted")


@ui.page("/digest")
def digest_page() -> None:
    layout("digest")
    with ui.column().classes("w-full max-w-5xl mx-auto p-6 gap-4"):
        ui.label("Weekly digest").classes("text-2xl font-semibold")
        ui.label("The top 5 opportunities from posts in the past 7 days.").classes("muted")
        ideas, md = pipeline.weekly_digest(S.settings, S.store)
        with ui.row().classes("gap-2"):
            ui.button("Download", icon="download",
                      on_click=lambda: ui.download.content(md, f"digest-{time.strftime('%Y-%m-%d')}.md")).props("outline rounded no-caps")
            ui.button("Copy to AI", icon="content_copy", on_click=lambda: copy_prompt(ideas)).props("outline rounded no-caps")
        if not ideas:
            ui.label("No ideas from the past week yet. Refresh data first.").classes("muted")
        for i in ideas:
            idea_card(i)


@ui.page("/import")
def import_page() -> None:
    """Sources & import page: post counts per source, recent refresh reports, file and paste import,
    suggested and custom feeds, and database clean-up.
    """
    layout("import")
    with ui.column().classes("w-full max-w-4xl mx-auto p-6 gap-5"):
        ui.label("Sources & import").classes("text-2xl font-semibold")

        @ui.refreshable
        def counts() -> None:
            c = S.store.count_by_source()
            with ui.row().classes("w-full gap-3"):
                for key, n in sorted(c.items(), key=lambda kv: -kv[1]):
                    with ui.column().classes("stat gap-0 grow"):
                        ui.label(f"{n:,}").classes("text-xl font-semibold")
                        ui.label(LABELS.get(key, key)).classes("text-xs muted")
                if not c:
                    ui.label("No posts yet.").classes("muted")
        counts()

        @ui.refreshable
        def recent() -> None:
            """List of the latest refresh reports (from any trigger); click one for its per-source details."""
            runs = S.store.recent_runs()
            with ui.column().classes("panel p-5 w-full gap-2"):
                ui.label("Recent refreshes").classes("font-semibold")
                if not runs:
                    ui.label("No refresh reports yet. Each refresh (from here, the command line, the daily timer or "
                             "an AI tool) is listed here from now on.").classes("text-sm muted")
                    return
                ui.label(f"The last {len(runs)} refreshes from here, the command line, the daily timer and AI tools. "
                         "Click one to see what each source did.").classes("text-sm muted")
                for r in runs:
                    data = r.get("data") or {}
                    status = r.get("status", "")
                    with ui.row().classes("w-full items-center no-wrap gap-3 cursor-pointer hover:opacity-80") as row:
                        ui.icon({"ok": "check_circle", "cancelled": "cancel", "failed": "error"}.get(status, "warning")) \
                            .style(f"color:{'#22c55e' if status == 'ok' else '#ef4444' if status == 'failed' else '#f59e0b'}")
                        ui.label(time.strftime("%d %b %H:%M", time.localtime(r.get("started") or 0))) \
                            .classes("text-sm w-28 shrink-0")
                        ui.label(TRIGGER_SHORT.get(r.get("trigger", ""), "other")).classes("text-xs muted w-24 shrink-0")
                        ui.label(data.get("mode") or "").classes("text-xs muted w-32 shrink-0")
                        ui.label(f"{data.get('new', 0):,} new · {data.get('requests', 0):,} requests"
                                 + (f" · {len(data.get('errors') or [])} warnings" if data.get("errors") else "")) \
                            .classes("text-sm grow")
                        ui.label(_secs(r.get("seconds", 0))).classes("text-xs muted shrink-0")
                    row.on("click", lambda r=r: report_dialog(r))
        recent()

        def after_import(n: int, what: str) -> None:
            S.stamp = -1
            counts.refresh()
            added.refresh()
            ui.notify(f"Imported {n} posts from {what}. They now appear in Ideas and What earns.",
                      type="positive" if n else "warning")

        @ui.refreshable
        def added() -> None:
            imports, feeds_ = S.store.groups("import"), S.store.groups("feed")
            if not imports and not feeds_:
                return
            with ui.column().classes("panel p-5 w-full gap-2"):
                ui.label("Posts you added").classes("font-semibold")
                ui.label("Delete an import or a feed's posts if you no longer want them. This removes them for good "
                         "(a feed that is still in your list is collected again at the next refresh).").classes("text-sm muted")
                for source, rows in (("import", imports), ("feed", feeds_)):
                    for community, n in rows:
                        with ui.row().classes("w-full items-center no-wrap gap-3"):
                            chip("Imported" if source == "import" else "Feed", "blue")
                            ui.label(community).classes("text-sm grow")
                            ui.label(f"{n:,} posts").classes("text-xs muted")
                            ui.button("Delete these posts", icon="delete_outline",
                                      on_click=lambda src=source, c=community, n=n: confirm_delete(src, c, n)) \
                                .props("flat dense rounded no-caps color=negative")

        def confirm_delete(source: str, community: str, n: int) -> None:
            with ui.dialog() as d, ui.card().classes("panel p-6 gap-3"):
                ui.label(f"Delete {n:,} posts from “{community}”?").classes("text-lg font-semibold")
                ui.label("This cannot be undone. Your notebook and notes are not touched.").classes("text-sm muted")
                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button("Cancel", on_click=d.close).props("flat no-caps")

                    def go() -> None:
                        deleted = S.store.delete_posts(source, community)
                        d.close()
                        S.changed()
                        counts.refresh()
                        added.refresh()
                        ui.notify(f"Deleted {deleted:,} posts.", type="positive")

                    ui.button("Delete", icon="delete", on_click=go).props("unelevated rounded no-caps color=negative")
            d.open()

        added()

        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("Import a file").classes("font-semibold")
            ui.label("CSV, JSON, Markdown/text or RSS/XML. Columns or fields that are recognised: title, text/body, "
                     "url/link, score/upvotes, comments, date, community. Author fields are ignored.").classes("text-sm muted")
            with ui.row().classes("gap-3"):
                label_in = ui.input("Name for this source (optional)", placeholder="e.g. Indie Hackers") \
                    .props("outlined dense").classes("w-80")
                file_branch = branch_select("Business branch (optional)")

            async def on_upload(e) -> None:
                data = await e.file.read()
                try:
                    n = pipeline.import_posts(S.store, data, e.file.name, label_in.value or None,
                                              file_branch.value or None)
                except Exception as exc:  # noqa: BLE001
                    ui.notify(f"Could not read {e.file.name}: {exc}", type="negative")
                    return
                after_import(n, e.file.name)

            ui.upload(on_upload=on_upload, multiple=True, auto_upload=True, label="Drop files here or click +") \
                .props('accept=".csv,.tsv,.json,.txt,.md,.xml,.rss,.atom" flat bordered').classes("w-full")
            template = "title,text,url,score,comments,date,community\nIs there a tool for X?,We do it by hand every week,https://example.com/post,12,5,2026-11-30,My forum\n"
            ui.button("Download CSV template", icon="download",
                      on_click=lambda: ui.download.content(template, "wouldpay-import-template.csv")).props("flat no-caps")

        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("Paste text").classes("font-semibold")
            ui.label("One post per block, separated by an empty line. The first line is the title; a link in the "
                     "block becomes its URL. Good for posts you copy from forums, Discord, Slack or emails.").classes("text-sm muted")
            with ui.row().classes("gap-3"):
                paste_label = ui.input("Name for this source", value="Pasted").props("outlined dense").classes("w-80")
                paste_branch = branch_select("Business branch (optional)")
            area = ui.textarea(placeholder="Is there a tool that...\nWe currently do it by hand...\nhttps://...").props("outlined autogrow").classes("w-full")

            def do_paste() -> None:
                if not (area.value or "").strip():
                    ui.notify("Paste some text first.", type="warning")
                    return
                n = pipeline.import_posts(S.store, area.value, "", paste_label.value or "Pasted",
                                          paste_branch.value or None)
                area.value = ""
                after_import(n, "pasted text")

            ui.button("Import text", icon="playlist_add", on_click=do_paste).props("unelevated rounded no-caps")

        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("Suggested feeds").classes("font-semibold")
            ui.label("Ready-made feeds from tool forums, WordPress plugin reviews and developer communities. "
                     "Switch on the ones you want; they are collected with Refresh data when “RSS feeds” is ticked.").classes("text-sm muted")
            preset_sw: dict[str, ui.switch] = {}
            groups_seen: dict[str, list[str]] = {}
            for pid, (group, _label, _url) in FEED_PRESETS.items():
                groups_seen.setdefault(group, []).append(pid)
            for group, pids in groups_seen.items():
                ui.label(group).classes("text-sm font-medium mt-1")
                with ui.row().classes("gap-x-6 gap-y-0 flex-wrap"):
                    for pid in pids:
                        preset_sw[pid] = ui.switch(FEED_PRESETS[pid][1], value=pid in S.settings.feed_presets)

            def save_presets() -> None:
                S.settings.feed_presets = [pid for pid, sw in preset_sw.items() if sw.value]
                if S.settings.feed_presets and "feeds" not in S.settings.sources:
                    S.settings.sources.append("feeds")
                save(S.settings)
                ui.notify(f"{len(S.settings.feed_presets)} suggested feeds on.", type="positive")

            with ui.row().classes("gap-2"):
                ui.button("All on", on_click=lambda: [sw.set_value(True) for sw in preset_sw.values()]).props("flat no-caps")
                ui.button("All off", on_click=lambda: [sw.set_value(False) for sw in preset_sw.values()]).props("flat no-caps")
                ui.button("Save", icon="save", on_click=save_presets).props("outline rounded no-caps")

        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("Your own RSS / Atom feeds").classes("font-semibold")
            ui.label("Add any feed URL (forums, blogs, newsletters, communities). Feeds are collected with "
                     "Refresh data when “RSS feeds” is ticked.").classes("text-sm muted")
            feeds = ui.input_chips("Feed URLs", value=list(S.settings.feeds)).props("outlined dense").classes("w-full")

            def save_feeds() -> None:
                S.settings.feeds = [u.strip() for u in feeds.value if u.strip().startswith(("http://", "https://"))]
                if S.settings.feeds and "feeds" not in S.settings.sources:
                    S.settings.sources.append("feeds")
                save(S.settings)
                feeds.value = list(S.settings.feeds)
                own_branches.refresh()
                ui.notify(f"Saved {len(S.settings.feeds)} feeds.", type="positive")

            async def fetch_now() -> None:
                save_feeds()
                await start_refresh(["feeds"])

            with ui.row().classes("gap-2"):
                ui.button("Save feeds", icon="save", on_click=save_feeds).props("outline rounded no-caps")
                ui.button("Save and fetch now", icon="sync", on_click=fetch_now).props("unelevated rounded no-caps")

        @ui.refreshable
        def own_branches() -> None:
            """A branch picker for each of your own feeds and web searches."""
            s = S.settings
            own = [("Feed", u) for u in s.feeds] + [("Web search", q) for q in s.web_queries]
            with ui.column().classes("panel p-5 w-full gap-2"):
                ui.label("Your sources by business branch").classes("font-semibold")
                ui.label("Attach your own feeds and web searches to a branch: their posts get that branch, so their "
                         "ideas show under it in the Branch filter (as well as ideas matched by the branch's words). "
                         "Attached sources are collected whenever their source is ticked, even if that branch or "
                         "the general branch is off. Add web searches in Settings → Web search.").classes("text-sm muted")
                if not own:
                    ui.label("You have no feeds or web searches of your own yet.").classes("text-sm muted")
                    return
                pickers = {}
                for kind, src in own:
                    with ui.row().classes("w-full items-center no-wrap gap-3"):
                        chip(kind, "blue")
                        ui.label(src).classes("text-sm grow min-w-0 truncate")
                        pickers[src] = branch_select("Branch", s.branch_of(src) or "")

                def save_branches() -> None:
                    s.source_branches = {src: sel.value for src, sel in pickers.items() if sel.value}
                    save(s)
                    S.changed()
                    ui.notify(f"{len(s.source_branches)} of your sources are attached to a branch. "
                              "New posts get it at the next refresh.", type="positive")

                ui.button("Save branches", icon="save", on_click=save_branches).props("outline rounded no-caps")

        own_branches()

        clean_buttons: list = []

        @ui.refreshable
        def cleanup() -> None:
            """Clean-up panel: delete old posts, one source's posts or all downloaded posts.

            "Old" means older than the longest time window any page uses, so nothing visible is lost.
            """
            clean_buttons.clear()
            longest = max(S.settings.days, S.settings.proof_days, S.settings.appstore_days)
            downloaded = {k: n for k, n in S.store.count_by_source().items() if k != "import"}
            with ui.column().classes("panel p-5 w-full gap-3"):
                ui.label("Clean up").classes("font-semibold")
                ui.label(f"The database is {sysinfo.size_text(S.store.size_bytes())} with {S.store.count_posts():,} posts. "
                         "Posts behind starred ideas or saved AI answers are always kept, and the database is compacted "
                         "after each clean-up. Not possible while a refresh runs.").classes("text-sm muted")
                with ui.row().classes("w-full items-center no-wrap gap-3"):
                    with ui.column().classes("gap-0 grow"):
                        ui.label(f"Posts older than {longest} days").classes("text-sm font-medium")
                        ui.label("No page looks further back than this, so these posts are not used. "
                                 "Imported posts are kept.").classes("text-xs muted")
                    clean_buttons.append(ui.button("Delete old posts", icon="history", on_click=lambda: confirm_clean(
                        "old", longest, f"Delete downloaded posts older than {longest} days?"))
                        .props("outline rounded no-caps color=negative"))
                with ui.row().classes("w-full items-center no-wrap gap-3"):
                    with ui.column().classes("gap-0 grow"):
                        ui.label("One source's posts").classes("text-sm font-medium")
                        ui.label("If the source is still ticked, the next refresh collects its posts again.") \
                            .classes("text-xs muted")
                    pick = ui.select({k: f"{LABELS.get(k, k)} ({n:,})" for k, n in downloaded.items()},
                                     label="Source").props("outlined dense").classes("w-56")
                    clean_buttons.append(ui.button("Delete", icon="delete_outline", on_click=lambda: confirm_clean(
                        "source", pick.value, f"Delete all posts from {LABELS.get(pick.value, pick.value)}?"))
                        .props("outline rounded no-caps color=negative"))
                with ui.row().classes("w-full items-center no-wrap gap-3"):
                    with ui.column().classes("gap-0 grow"):
                        ui.label("All downloaded posts").classes("text-sm font-medium")
                        ui.label("Start fresh. Imported posts, the notebook, the hidden list and AI answers stay.") \
                            .classes("text-xs muted")
                    clean_buttons.append(ui.button("Delete all downloaded", icon="delete_forever", on_click=lambda: confirm_clean(
                        "all", None, f"Delete all {sum(downloaded.values()):,} downloaded posts?"))
                        .props("outline rounded no-caps color=negative"))
        cleanup()

        def confirm_clean(kind: str, arg, question: str) -> None:
            if kind == "source" and not arg:
                ui.notify("Pick a source first.", type="warning")
                return
            with ui.dialog() as d, ui.card().classes("panel p-6 gap-3"):
                ui.label(question).classes("text-lg font-semibold")
                ui.label("This cannot be undone. Posts behind starred ideas or AI answers are kept.").classes("text-sm muted")
                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button("Cancel", on_click=d.close).props("flat no-caps")

                    async def go() -> None:
                        d.close()
                        await do_clean(kind, arg)

                    ui.button("Delete", icon="delete", on_click=go).props("unelevated rounded no-caps color=negative")
            d.open()

        async def do_clean(kind: str, arg) -> None:
            """Run one clean-up in a background thread, then compact the database and refresh the panels.

            Refused while a refresh or another clean-up runs, so they never write to the database at the same time.
            """
            if S.busy or S.store.refresh_running():
                ui.notify("A refresh or clean-up is running. Try again when it has finished.", type="warning")
                return

            def work(path) -> tuple[int, int]:
                st = Store(path)
                try:
                    if kind == "old":
                        n = st.delete_older_than(arg)
                    elif kind == "source":
                        n = st.delete_source(arg)
                    else:
                        n = st.delete_downloaded()
                    return n, st.compact()
                finally:
                    st.db.close()

            S.cleaning = True
            try:
                n, freed = await run.io_bound(work, S.store.path)
            except Exception as exc:  # noqa: BLE001 - show any failure to the user
                ui.notify(f"Clean-up failed: {exc}", type="negative")
                return
            finally:
                S.cleaning = False
            S.changed()
            counts.refresh()
            added.refresh()
            cleanup.refresh()
            ui.notify(f"Deleted {n:,} posts and freed {sysinfo.size_text(freed)}.", type="positive")

        seen = {"done": S.done_seq}

        def page_tick() -> None:
            for b in clean_buttons:
                b.enabled = not S.busy
            if S.done_seq != seen["done"]:  # a refresh finished: show its report and the new counts
                seen["done"] = S.done_seq
                counts.refresh()
                recent.refresh()
                cleanup.refresh()

        page_tick()
        ui.timer(2.0, page_tick)


@ui.page("/settings")
def settings_page() -> None:
    """Settings page: AI provider, profile, sources and their queries, noise filters, watch words and daily refresh."""
    layout("settings")
    s = S.settings
    found = runner.detect_providers(s.ai_commands)
    pack_sw: dict[str, ui.switch] = {}  # business branch switches (filled further down)
    branch_warn: list[ui.label] = []  # warning shown when the general branch and every pack are off
    with ui.column().classes("w-full max-w-4xl mx-auto p-6 gap-5"):
        ui.label("Settings").classes("text-2xl font-semibold")
        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("AI for the Analyze buttons").classes("font-semibold")
            opts = {p: f"{runner.PROVIDER_NAMES[p]} {'✓ installed' if found.get(p) else '✗ not found'}"
                    for p in ("claude", "codex", "gemini")}
            opts["copy"] = "Copy to AI (paste into any chat)"
            provider = ui.radio(opts, value=s.ai_provider)
            ui.label("The AI tools run in an empty folder with their tools and file access switched off. "
                     "Your subscription is used; no API key is needed.").classes("text-xs muted")
            check_top = ui.number("“AI check” looks at the top N ideas", value=s.ai_check_top, min=5, max=50) \
                .props("outlined dense").classes("w-64")
        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("Your profile (for the “Fit with you” rating)").classes("font-semibold")
            skills = ui.input_chips("Skills", value=list(s.profile.skills)).props("outlined dense").classes("w-full")
            interests = ui.input_chips("Interests", value=list(s.profile.interests)).props("outlined dense").classes("w-full")
            hours = ui.number("Hours per week", value=s.profile.hours_per_week, min=1, max=80).props("outlined dense").classes("w-40")
        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("Sources to collect from by default").classes("font-semibold")
            counts = S.store.count_by_source()
            count_key = {"feeds": "feed"}
            src_boxes = {}
            for sid, (label, desc) in SOURCES.items():
                with ui.row().classes("items-start no-wrap gap-2"):
                    src_boxes[sid] = ui.checkbox(value=sid in s.sources)
                    with ui.column().classes("gap-0"):
                        ui.label(f"{label} · {counts.get(count_key.get(sid, sid), 0):,} posts").classes("font-medium")
                        ui.label(desc).classes("text-xs muted")
            days = ui.number("Look at the last N days", value=s.days, min=1, max=365).props("outlined dense").classes("w-48")
        with ui.column().classes("panel p-5 w-full gap-2"):
            ui.label("Noise filters").classes("font-semibold")
            ui.label("Posts these catch are hidden (see Notebook → Hidden) or get a lower score. Nothing is deleted.").classes("text-xs muted")
            filter_sw = {}
            for fid, (label, desc) in FILTERS.items():
                with ui.row().classes("items-start no-wrap gap-2"):
                    filter_sw[fid] = ui.switch(value=s.filters.get(fid, True))
                    with ui.column().classes("gap-0"):
                        ui.label(label).classes("font-medium")
                        ui.label(desc).classes("text-xs muted")
        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("Watch words and daily refresh").classes("font-semibold")
            watch = ui.input_chips("Watch words (notify me when a new post mentions one)", value=list(s.watch_words)) \
                .props("outlined dense").classes("w-full")
            watch_limit: dict[str, ui.select] = {}
            if s.watch_words:
                ui.label("Limit a word to branches (empty = everywhere). New words can be limited after saving.") \
                    .classes("text-xs muted")
                branch_opts = {pid: p["label"] for pid, p in s.all_packs.items()}
                with ui.row().classes("gap-3"):
                    for w in s.watch_words:
                        watch_limit[w] = ui.select(branch_opts, multiple=True, label=f"“{w}” only in",
                                                   value=[b for b in (s.watch_branches or {}).get(w, []) if b in branch_opts]) \
                            .props("outlined dense use-chips").classes("w-64")
            with ui.row().classes("items-center gap-4"):
                alerts_on = ui.switch("Alert me when an idea starts Growing or gets new money proof",
                                      value=s.growing_alerts).tooltip("A desktop notification after each refresh")
                watch_n = ui.number("Re-check competitors of starred ideas monthly (max ideas, 0 = off)",
                                    value=s.watch_starred, min=0, max=50).props("outlined dense").classes("w-96") \
                    .tooltip("3 Brave searches per idea, once a month, during a refresh")
                daily_on = ui.switch("Refresh automatically every day", value=s.daily_refresh)
                daily_at = ui.input("at (24-hour time)", value=s.daily_time).props("outlined dense").classes("w-36")
            ui.label("Runs in the background even when the app is closed (a small systemd timer on your PC). "
                     f"Status: {daily.status()}.").classes("text-xs muted")
        with ui.expansion("Reddit settings", icon="forum").classes("panel w-full"):
            ui.label("Used only by the \u201cReddit (direct)\u201d source. Reddit closed its RSS feeds (13 Nov 2026) and "
                     "new API access (31 Oct 2026), so direct reading is often refused. To get Reddit posts, tick "
                     "Web search and add a free Brave key below.").classes("text-sm muted")
            groups = {}
            for g, subs in s.subreddits.items():
                groups[g] = ui.input_chips(f"Subreddits: {g}", value=list(subs)).props("outlined dense").classes("w-full")
            phrases = ui.input_chips("Reddit search phrases", value=list(s.search_phrases)).props("outlined dense").classes("w-full")
        with ui.expansion("Stack Exchange, GitHub and dev.to settings", icon="hub").classes("panel w-full"):
            se_sites = ui.input_chips("Stack Exchange sites", value=list(s.se_sites)).props("outlined dense").classes("w-full")
            se_phr = ui.input_chips("Stack Exchange search phrases", value=list(s.se_phrases)).props("outlined dense").classes("w-full")
            gh_q = ui.input_chips("GitHub issue searches", value=list(s.github_queries)).props("outlined dense").classes("w-full")
            gh_min = ui.number("GitHub: minimum 👍 reactions", value=s.github_min_reactions, min=0).props("outlined dense").classes("w-56")
            gh_labels = ui.input("GitHub: only issues with one of these labels (comma-separated, empty = any)",
                                 value=s.github_labels).props("outlined dense").classes("w-full")
            gh_bugs = ui.switch("GitHub: skip issues labelled “bug”", value=s.github_skip_bugs)
            dv = ui.input_chips("dev.to tags", value=list(s.devto_tags)).props("outlined dense").classes("w-full")
            ui.label("Optional: set GITHUB_TOKEN in your environment for higher GitHub limits.").classes("text-xs muted")
        with ui.expansion("Bluesky and App Store settings", icon="reviews").classes("panel w-full"):
            bs_q = ui.input_chips("Bluesky searches (public posts, no account needed)",
                                  value=list(s.bluesky_queries)).props("outlined dense").classes("w-full")
            as_terms = ui.input_chips("App Store: kinds of apps to read 1-3 star reviews of",
                                      value=list(s.appstore_terms)).props("outlined dense").classes("w-full")
            with ui.row().classes("gap-3"):
                as_n = ui.number("Apps per kind", value=s.appstore_apps_per_term, min=1, max=10).props("outlined dense").classes("w-40")
                as_c = ui.input("Store country (2 letters)", value=s.appstore_country).props("outlined dense").classes("w-48")
            ui.label("Apple's review feed is sometimes empty for an app; WouldPay just tries again next refresh.").classes("text-xs muted")
        with ui.expansion("Web search (Brave) settings", icon="travel_explore").classes("panel w-full"):
            from ..sources.websearch import brave_key
            ui.label("Finds posts on Reddit, Quora, Indie Hackers, Product Hunt, the HubSpot community, software "
                     "review sites (G2, Capterra, Trustpilot, Chrome Web Store) and Upwork jobs through Brave Search, "
                     "without contacting those sites. It is also the way to get Reddit posts now that Reddit has "
                     "closed its RSS feeds and new API access. "
                     "Get a free key at brave.com/search/api. It is saved only on this computer "
                     f"({keys_path()}, readable only by you).").classes("text-sm muted")
            key_in = ui.input("Brave Search API key", password=True, password_toggle_button=True,
                              placeholder="saved" if brave_key() else "").props("outlined dense").classes("w-full")
            ui.label("Ready-made searches").classes("font-medium")
            web_sw: dict[str, ui.switch] = {}
            web_cost = ui.label().classes("text-xs muted")

            def show_cost() -> None:
                est = branches.brave_estimate(s, packs=[k for k, sw in pack_sw.items() if sw.value],
                                              presets=[pid for pid, sw in web_sw.items() if sw.value],
                                              own=list(web_q.value or []))
                n, packs_n = est["per_refresh"], sum(est["packs"].values())
                web_cost.text = (f"{n} searches per refresh, about {est['base']} a month with a daily refresh "
                                 f"(searches made in the last {s.cache_hours:g} hours are reused)"
                                 + (f", plus about {packs_n} for {len(est['packs'])} business branch pack(s) "
                                    "(weekly)" if est["packs"] else "")
                                 + (f", plus up to {est['watch']} for the monthly re-check of starred ideas"
                                    if est["watch"] else "")
                                 + f" = about {est['total']} a month. Each “Check competitors” uses 3 more. "
                                 f"Brave's free monthly credit covers about {BRAVE_FREE_SEARCHES}.")
                web_cost.style("color:var(--bad)" if est["total"] > BRAVE_FREE_SEARCHES else "")
                on = [k for k, sw in pack_sw.items() if sw.value]
                for w in branch_warn:
                    w.text = ("" if GENERAL_BRANCH in on else
                              "The general branch is off: your general searches (the source settings below) are "
                              "skipped" + (", and no other pack is on, so a refresh collects nothing." if not on
                                           else "; only the packs that are on are searched."))

            groups_seen: list[str] = []
            for pid, (group, _label, _q) in WEB_PRESETS.items():
                if group not in groups_seen:
                    groups_seen.append(group)
            for group in groups_seen:
                ui.label(group).classes("text-sm muted mt-1")
                with ui.row().classes("gap-x-6 gap-y-0"):
                    for pid, (g, label, query) in WEB_PRESETS.items():
                        if g == group:
                            web_sw[pid] = ui.switch(label, value=pid in s.web_presets, on_change=lambda _e: show_cost())
                            web_sw[pid].tooltip(query)
            ui.label("Upwork results are job posts, so most land in the Hiring list. Review results are short "
                     "snippets from the search engine.").classes("text-xs muted")
            web_q = ui.input_chips("Your own web searches (for example site:example.com \"is there a tool\")",
                                   value=list(s.web_queries), on_change=lambda _e: show_cost()) \
                .props("outlined dense").classes("w-full")
            show_cost()

        with ui.expansion("Money proof: TrustMRR (verified revenue)", icon="verified").classes("panel w-full"):
            from ..sources.trustmrr import trustmrr_key
            ui.label("Optional. With your own TrustMRR API key, ideas get a “Verified” money badge when a similar "
                     "startup has revenue verified from its payment provider. Once a week the app asks for the top "
                     "10 startups by revenue in about 11 categories (one request every 6.5 s, within the 10 a minute "
                     "limit). Only each startup's name, category, description, MRR, revenue and website are kept; "
                     "nothing about founders. TrustMRR's terms forbid republishing its data, so it stays on this "
                     "computer and is never sent to AI tools or exports for others. Get a key at trustmrr.com. "
                     f"It is saved only on this computer ({keys_path()}).").classes("text-sm muted")
            tm_in = ui.input("TrustMRR API key", password=True, password_toggle_button=True,
                             placeholder="saved" if trustmrr_key() else "").props("outlined dense").classes("w-full")
            ui.label(f"{len(S.store.trustmrr_rows())} startups stored.").classes("text-xs muted")

            def forget_trustmrr() -> None:
                save_key("trustmrr_api_key", "")
                n = S.store.clear_trustmrr()
                tm_in.props("placeholder=")
                S.changed()
                ui.notify(f"TrustMRR key removed and {n} startups deleted.", type="positive")

            ui.button("Remove key and delete TrustMRR data", icon="delete_outline", on_click=forget_trustmrr) \
                .props("flat rounded no-caps")

        @ui.refreshable
        def branch_panel() -> None:
            """Switches for every pack (built-in and yours), the Brave estimate and the AI pack builder."""
            ui.label("“Software, AI and automation” is the general branch, on by default: while it is on, the "
                     "general searches set per source on this page run (subreddit groups, Hacker News, Stack Exchange, "
                     "GitHub, dev.to, Bluesky and App Store searches, ready-made web searches and feeds), plus its own "
                     "weekly AI searches (r/ChatGPT, r/AI_Agents, r/LocalLLaMA, r/automation, r/nocode). Switch it "
                     "off to search only the packs you pick.").classes("text-sm muted")
            ui.label("Each other pack adds searches for one kind of business: its Reddit communities (through Brave web "
                     "search only), a few web, Stack Exchange and Hacker News searches, and App Store reviews. Ideas "
                     "that use the pack's words get a branch tag; filter by Branch on the Ideas page. Pack searches "
                     "run once a week, so a pack costs about 26 Brave searches a month.").classes("text-sm muted")
            old = {k: sw.value for k, sw in pack_sw.items()}
            pack_sw.clear()
            with ui.row().classes("gap-x-6 gap-y-0"):
                for pid, pack in s.all_packs.items():
                    on = old.get(pid, pid in s.branches)
                    with ui.row().classes("items-center no-wrap gap-0"):
                        pack_sw[pid] = ui.switch(pack["label"] + (" (yours)" if pid in s.custom_branches else ""),
                                                 value=on, on_change=lambda _e: show_cost())
                        pack_sw[pid].tooltip("Reddit: " + ", ".join("r/" + x for x in pack["subreddits"])
                                             + " · words: " + ", ".join(pack["keywords"][:8]) + "…")
                        if pid in s.custom_branches:
                            ui.button(icon="delete_outline", on_click=lambda pid=pid: delete_pack(pid)) \
                                .props("flat round dense size=sm").tooltip("Delete this pack of yours")
            branch_warn.clear()
            branch_warn.append(ui.label().classes("text-sm").style("color:var(--warn)"))
            with ui.row().classes("w-full items-center gap-2"):
                name_in = ui.input("Build a pack with AI: name a business branch",
                                   placeholder="e.g. dog groomers, wedding photographers").props("outlined dense").classes("grow")
                ui.button("Build with AI", icon="auto_awesome", on_click=lambda: build_pack(name_in.value or "")) \
                    .props("unelevated rounded no-caps")
            ui.label("Your AI (chosen above) drafts the pack; you check and edit it before anything is saved. "
                     "With “Copy to AI”, the prompt is copied and you paste the reply.").classes("text-xs muted")

        def delete_pack(pid: str) -> None:
            s.custom_branches.pop(pid, None)
            s.branches = [b for b in s.branches if b != pid]
            save(s)
            branch_panel.refresh()
            show_cost()
            ui.notify("Pack deleted", type="positive")

        async def build_pack(name: str) -> None:
            from ..ai import packs as aipacks

            if not name.strip():
                ui.notify("Type the name of a business branch first.", type="warning")
                return
            if provider.value == "copy":
                await copy_text(aipacks.pack_prompt(name), "Prompt copied. Paste the AI's JSON reply into the box.")
                pack_review(name, "")
                return
            n = ui.notification(f"Asking {runner.PROVIDER_NAMES.get(provider.value, provider.value)} for a pack…",
                                spinner=True, timeout=None)
            try:
                reply = await run.io_bound(runner.run, provider.value, aipacks.pack_prompt(name), s.ai_timeout,
                                           s.ai_commands)
            except runner.AIError as exc:
                n.dismiss()
                ui.notify(str(exc), type="negative", multi_line=True)
                return
            n.dismiss()
            pack_review(name, reply)

        def pack_review(name: str, reply: str) -> None:
            """Show the AI's draft as editable JSON. It is checked strictly and saved only on Save pack."""
            from ..ai import packs as aipacks

            text = reply
            try:
                text = json.dumps(aipacks.parse_pack(reply), indent=1, ensure_ascii=False) if reply else ""
            except branches.PackError:
                pass  # show the raw reply; the check below explains what is wrong
            with ui.dialog() as d, ui.card().classes("panel w-[760px] max-w-full p-6 gap-3"):
                ui.label(f"New branch pack: {name}").classes("text-lg font-semibold")
                ui.label("Check the communities and words, edit if needed, then save. Nothing is saved before that.") \
                    .classes("text-sm muted")
                box = ui.textarea(value=text, placeholder="Paste the AI's JSON reply here") \
                    .props("outlined autogrow").classes("w-full font-mono text-xs")
                msg = ui.label().classes("text-sm").style("color:var(--bad)")

                def save_pack() -> None:
                    try:
                        pack = aipacks.parse_pack(box.value or "")
                    except branches.PackError as exc:
                        msg.text = f"Not saved: {exc}"
                        return
                    pid = branches.slugify(pack["label"] or name, set(s.custom_branches))
                    s.custom_branches[pid] = pack
                    s.branches = list(dict.fromkeys([*[k for k, sw in pack_sw.items() if sw.value], pid]))
                    save(s)
                    d.close()
                    branch_panel.refresh()
                    show_cost()
                    ui.notify(f"Saved and switched on: {pack['label']}", type="positive")

                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button("Cancel", on_click=d.close).props("flat no-caps")
                    ui.button("Save pack", icon="save", on_click=save_pack).props("unelevated rounded no-caps")
            d.open()

        with ui.expansion("Business branches (niche packs)", icon="storefront").classes("panel w-full"):
            branch_panel()
            show_cost()  # now that the pack switches exist
            ui.label("The Brave estimate in Web search settings includes the packs that are on.").classes("text-xs muted")

        def do_save() -> None:
            """Copy every field into the settings, save them, and turn the daily timer on or off if it changed.

            A new Brave key is stored in keys.toml (not config.toml) and the field is cleared.
            """
            s.ai_provider = provider.value
            s.profile.skills, s.profile.interests = list(skills.value), list(interests.value)
            s.profile.hours_per_week = int(hours.value or 10)
            s.subreddits = {g: list(w.value) for g, w in groups.items()}
            s.search_phrases = list(phrases.value)
            s.sources = [sid for sid, box in src_boxes.items() if box.value]
            s.se_sites, s.se_phrases = list(se_sites.value), list(se_phr.value)
            s.github_queries, s.github_min_reactions = list(gh_q.value), int(gh_min.value or 0)
            s.devto_tags, s.web_queries = list(dv.value), list(web_q.value)
            s.web_presets = [pid for pid, sw in web_sw.items() if sw.value]
            s.branches = [pid for pid, sw in pack_sw.items() if sw.value]
            s.bluesky_queries, s.appstore_terms = list(bs_q.value), list(as_terms.value)
            s.appstore_apps_per_term = max(1, min(10, int(as_n.value or 3)))
            c = (as_c.value or "us").strip().lower()
            s.appstore_country = c if len(c) == 2 and c.isalpha() else "us"
            if key_in.value:
                save_key("brave_api_key", key_in.value.strip())
                key_in.value = ""
            if tm_in.value:
                save_key("trustmrr_api_key", tm_in.value.strip())
                tm_in.value = ""
            s.days = int(days.value or 30)
            s.ai_check_top = int(check_top.value or 20)
            s.filters = {fid: bool(sw.value) for fid, sw in filter_sw.items()}
            s.github_labels, s.github_skip_bugs = (gh_labels.value or "").strip(), bool(gh_bugs.value)
            s.watch_words = [w.strip() for w in watch.value if w.strip()]
            s.growing_alerts = bool(alerts_on.value)
            s.watch_starred = max(0, min(50, int(watch_n.value or 0)))
            s.watch_branches = {w: list(sel.value or []) for w, sel in watch_limit.items()
                                if w in s.watch_words and sel.value}
            msg = ""
            if daily_on.value != s.daily_refresh or (daily_on.value and daily_at.value != s.daily_time):
                try:
                    msg = daily.enable(daily_at.value.strip()) if daily_on.value else daily.disable()
                except ValueError as exc:
                    ui.notify(str(exc), type="warning")
                    return
                s.daily_refresh, s.daily_time = bool(daily_on.value), daily_at.value.strip()
            path = save(s)
            S.stamp = -1
            ui.notify(f"Saved to {path}" + (f". {msg}" if msg else ""), type="positive", multi_line=True)

        ui.button("Save settings", icon="save", on_click=do_save).props("unelevated rounded no-caps")

        with ui.column().classes("panel p-5 w-full gap-3"):
            ui.label("Backup and restore").classes("font-semibold")
            ui.label("Saves your notebook, notes, hidden list, AI answers and imported posts to one file. "
                     "Downloaded posts are not included; they come back with Refresh data.").classes("text-xs muted")
            ui.button("Download backup", icon="download", on_click=lambda: ui.download.content(
                json.dumps(S.store.export_user_data(), ensure_ascii=False, indent=1),
                f"wouldpay-backup-{time.strftime('%Y-%m-%d')}.json")).props("outline rounded no-caps")

            async def on_restore(e) -> None:
                try:
                    counts = S.store.import_user_data(json.loads(await e.file.read()))
                except (ValueError, TypeError) as exc:
                    ui.notify(f"Could not restore: {exc}", type="negative")
                    return
                S.changed()
                ui.notify("Restored: " + ", ".join(f"{k} {v}" for k, v in counts.items()), type="positive")

            ui.upload(on_upload=on_restore, auto_upload=True, label="Restore from a backup file") \
                .props('accept=".json" flat bordered').classes("w-full")


def run_ui(settings: Settings | None = None, port: int = 8765, open_browser: bool = True) -> None:
    if settings is not None:
        S.settings = settings
    poll()
    app.timer(5.0, poll)
    app.add_static_files("/static", str(__import__("pathlib").Path(__file__).parent / "static"))
    ui.run(host="127.0.0.1", port=port, title="WouldPay", dark=S.settings.theme != "light", reload=False, show=open_browser,
           favicon=__import__("pathlib").Path(__file__).parent / "static" / "icon.svg", show_welcome_message=False)
