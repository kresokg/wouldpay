# WouldPay: notes for AI coding tools

WouldPay finds software, marketing and automation ideas people would pay for, from public posts.
It has a NiceGUI web app (`wouldpay` or `wouldpay web`), a CLI, an MCP server and optional AI checks
through the user's own Claude Code, Codex or Gemini CLIs. See README.md and docs/developing.md.

## Rules

- Only public posts, read politely (rate limits, terms of each site). Never store usernames, handles, author names
  or other personal data.
- Never ask for API keys in chat and never commit keys. Keys live in `~/.config/wouldpay/keys.toml` or environment
  variables.
- TrustMRR data stays local: its terms forbid republishing it or feeding it to AI. Never put it in AI prompts,
  MCP answers or exports (only a count of verified matches), and never call its per-startup detail endpoint.
- Anything that uses Brave must be counted in `branches.brave_estimate`, so the default setup stays within
  Brave's free monthly credit.
- Keep it light: no heavy new libraries, no extra background servers. Tests never touch the network.
- Update docs in `docs/` when behaviour changes. Explain changes in plain, simple language.

## Working

- Setup: `scripts/install.sh` (makes `.venv`). Tests: `.venv/bin/python -m pytest -q` (no network needed).
- Data: `~/.local/share/wouldpay`. Settings: `~/.config/wouldpay/config.toml`.
- Sources live in `src/wouldpay/sources/`, jobs in `pipeline.plan_jobs`, labels and defaults in `config.py`.
- Noise filters are in `brain/noise.py` (each one switchable in Settings); scoring in `brain/score.py`.
- Business branches: packs in `config.BRANCH_PACKS`, logic in `branches.py`. See docs/developing.md for the
  full layout.
- Personal notes go in `CLAUDE.local.md`, which git ignores.
