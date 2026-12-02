# Getting started

## What you need

- Ubuntu (other Linux desktops work too)
- Python 3.11 or newer (3.14 is fine)
- About 300 MB of free RAM while the web app runs
- Optional: Claude Code, Codex CLI or Gemini CLI, signed in, for AI analysis

## Install

```bash
git clone https://github.com/kresokg/wouldpay.git ~/Projects/wouldpay
cd ~/Projects/wouldpay
./scripts/install.sh
```

The installer:

1. creates a private Python environment in `.venv` (nothing is installed system-wide),
2. installs the app and its three libraries (`httpx`, `nicegui`, `mcp`),
3. adds the `wouldpay` command to `~/.local/bin`,
4. adds a **WouldPay** shortcut to your desktop and app menu,
5. writes an editable settings file to `~/.config/wouldpay/config.toml`.

To use a specific Python, run `PYTHON=python3.14 ./scripts/install.sh`.

If the desktop icon shows "Allow launching", right-click it and choose **Allow Launching** once.

## First run

1. Click the **WouldPay** icon. A browser tab opens at `http://127.0.0.1:8765`.
2. Click **Refresh data**. The progress bar shows each request. The first run takes a few minutes, because each
   site is asked politely, one request at a time. Later runs reuse anything downloaded in the last 6 hours.
   For Reddit posts, add a free Brave key in Settings and tick Web search (see [Sources](sources.md#reddit)).
3. Browse ideas, star the good ones, and try **AI card** on the best.

To stop the app, right-click the icon and choose **Stop WouldPay**, or run `wouldpay stop`.

## Updating

```bash
cd ~/Projects/wouldpay && git pull && ./scripts/install.sh
```

## Uninstall

```bash
rm -rf ~/Projects/wouldpay ~/.local/bin/wouldpay \
  ~/.local/share/applications/wouldpay.desktop ~/Desktop/wouldpay.desktop \
  ~/.local/share/icons/hicolor/scalable/apps/wouldpay.svg
# your data and settings:
rm -rf ~/.local/share/wouldpay ~/.config/wouldpay
```
