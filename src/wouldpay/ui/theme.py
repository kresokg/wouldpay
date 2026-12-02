"""Look and feel: a dark and a light theme on top of Quasar + Tailwind.

All colours are CSS variables. Quasar puts ``body--dark`` or ``body--light`` on the page,
and the light values below override the dark defaults.
"""

from nicegui import ui

CSS = """
:root { --bg: #0b0f17; --panel: #121826; --panel-2: #172033; --line: #243049; --text: #e6e9f2; --muted: #8b95ad;
        --accent: #7c8cff; --good: #34d399; --warn: #fbbf24; --bad: #f87171;
        --header-bg: rgba(11,15,23,.85); --hover-line: #3a4a70; --chip-bg: #1d2740; --chip-text: #c3cae0;
        --red-text: #fca5a5; --green-text: #6ee7b7; --orange-text: #fdba74; --ai-text: #cdb8ff; --blue-text: #b4bdff;
        --nav-text: #c7ceff; --link: #a5b0ff; --ai-score: #b99bff; --shadow: rgba(0,0,0,.45); }
body.body--light { --bg: #f5f7fb; --panel: #ffffff; --panel-2: #f8f9fd; --line: #dfe3ee; --text: #1a2133; --muted: #5d6781;
        --accent: #5b6cf0; --good: #059669; --warn: #d97706; --bad: #dc2626;
        --header-bg: rgba(255,255,255,.85); --hover-line: #b7c0dc; --chip-bg: #eef1f8; --chip-text: #3b4560;
        --red-text: #b91c1c; --green-text: #047857; --orange-text: #c2410c; --ai-text: #6d3fd6; --blue-text: #4352d6;
        --nav-text: #3f4fd8; --link: #4352d6; --ai-score: #7b4ee0; --shadow: rgba(30,40,70,.15); }
body { background: var(--bg) !important; color: var(--text);
       font-family: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", Ubuntu, Roboto, sans-serif; }
.q-header { background: var(--header-bg) !important; color: var(--text) !important; backdrop-filter: blur(10px); border-bottom: 1px solid var(--line); }
.q-drawer { background: var(--panel) !important; border-right: 1px solid var(--line); }
.panel { background: var(--panel); border: 1px solid var(--line); border-radius: 16px; }
.idea-card { background: linear-gradient(180deg, var(--panel-2), var(--panel)); border: 1px solid var(--line);
             border-radius: 18px; transition: transform .15s ease, border-color .15s ease; }
.idea-card:hover { transform: translateY(-2px); border-color: var(--hover-line); }
.muted { color: var(--muted); }
.score-ring { width: 58px; height: 58px; border-radius: 50%; display: grid; place-items: center; font-weight: 700;
              font-size: 18px; color: var(--text); }
.bar { height: 6px; border-radius: 99px; background: var(--line); overflow: hidden; }
.bar > div { height: 100%; border-radius: 99px; background: linear-gradient(90deg, #6d7bff, #9b6dff); }
.chip { font-size: 12px; padding: 2px 10px; border-radius: 99px; background: var(--chip-bg); color: var(--chip-text); border: 1px solid var(--line); }
.chip-red { background: rgba(248,113,113,.12); color: var(--red-text); border-color: rgba(248,113,113,.35); }
.chip-green { background: rgba(52,211,153,.12); color: var(--green-text); border-color: rgba(52,211,153,.35); }
.chip-orange { background: rgba(251,146,60,.14); color: var(--orange-text); border-color: rgba(251,146,60,.4); }
.chip-ai { background: rgba(155,109,255,.16); color: var(--ai-text); border-color: rgba(155,109,255,.45); font-weight: 600; }
.undo-area { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); z-index: 3000; }
.undo-bar { background: var(--chip-bg); color: var(--text); border: 1px solid var(--line); border-radius: 14px; padding: 8px 14px;
            box-shadow: 0 10px 30px var(--shadow); }
.chip-blue { background: rgba(124,140,255,.14); color: var(--blue-text); border-color: rgba(124,140,255,.35); }
.nav-btn { justify-content: flex-start !important; border-radius: 12px !important; text-transform: none !important; }
.nav-active { background: rgba(124,140,255,.16) !important; color: var(--nav-text) !important; }
.stat { background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: 14px 18px; }
.q-field--outlined .q-field__control { border-radius: 12px !important; }
a { color: var(--link); }
body.body--light .q-card, body.body--light .q-menu, body.body--light .q-dialog__inner > div { color: var(--text); }
.md-body h1 { font-size: 1.35rem; font-weight: 600; line-height: 1.3; margin-bottom: .5rem; }
.md-body h2 { font-size: 1.1rem; margin-top: 1rem; font-weight: 600; } .md-body ul { list-style: disc; padding-left: 1.2rem; }
"""


THEMES = ("dark", "light")


def apply(name: str = "dark"):
    """Set up colours for the page. Returns the dark-mode switch so the header button can flip it."""
    mode = ui.dark_mode(name != "light")
    ui.colors(primary="#7c8cff", secondary="#9b6dff", accent="#34d399", positive="#34d399", negative="#f87171",
              warning="#fbbf24", dark="#0b0f17", dark_page="#0b0f17")
    ui.add_css(CSS)
    return mode


def score_color(score: float) -> str:
    if score >= 70:
        return "#34d399"
    if score >= 50:
        return "#7c8cff"
    if score >= 30:
        return "#fbbf24"
    return "#8b95ad"
