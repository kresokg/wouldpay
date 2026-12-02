# Developing

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

## Dev mode

```bash
wouldpay stop   # if the app is already running
wouldpay dev
```

`wouldpay dev` runs the web app on the usual port and watches `src/wouldpay/`. When you save, add or delete a
file there, it restarts the app and open browser tabs refresh by themselves. If a change breaks the app (for
example a syntax error), the error is printed and the app comes back on your next save. Quit with Ctrl+C or
`wouldpay stop`. To make the desktop icon start the app in dev mode too, set `WOULDPAY_DEV=1` in your session
(for example in `~/.profile`); it then swaps out an app that was started without dev mode.

Tests use made-up sample posts (`tests/sample_data.py`) and never touch the network.

## Layout

```text
src/wouldpay/
  sources/      base.py (polite HTTP client), hn.py, stackexchange.py, github.py, devto.py, bluesky.py,
                appstore.py, feeds.py, websearch.py (Brave), reddit.py (direct, off by default), importer.py,
                trustmrr.py (verified revenue, needs a key)
  brain/        signals.py (rules), noise.py (filters), score.py (ratings + ideas, money proof in the rating),
                group.py, proof.py (claimed revenue), trend.py (8-week trends), money.py (money proof levels),
                pricing.py (price suggestion, demand vs supply), mine.py (your own ideas)
  ai/           judge.md (single source of judging rules), prompts.py, runner.py (locked-down CLIs), analyze.py,
                packs.py (AI branch pack builder)
  ui/           app.py (NiceGUI pages), theme.py, static/icon.svg
  config.py     settings, defaults, ready-made searches, branch packs (BRANCH_PACKS), pain-map words
  branches.py   branch packs: checks, searches, Brave estimate, tagging ideas
  validate.py   Check competitors, gap finder
  alerts.py     alerts after a refresh, monthly re-check of starred ideas
  dashboard.py  Branches page numbers and pain map
  pipeline.py   refresh, load ideas/proof, filters, digest
  store.py      SQLite: posts, fetch cache, notebook, AI answers, trend history, TrustMRR, your ideas, alerts
  report.py     Markdown and CSV
  backup.py     daily database copy after a refresh
  mcp_server.py MCP tools for Claude Code, Gemini CLI, Codex and ChatGPT
  cli.py        command line
integrations/   claude-code plugin, gemini extension, codex files
scripts/        install.sh, launch.sh, sync_instructions.py
```

## Adding a source

Write a class in `sources/` that returns `Post` objects (never author data), then add jobs for it in
`pipeline.plan_jobs`.
