#!/usr/bin/env bash
# One-click launcher used by the desktop shortcut.
#   launch.sh         start the web app if needed and open it in a browser tab
#                     (with WOULDPAY_DEV=1 it starts in dev mode: it restarts and the tab refreshes when files
#                     in src/ change or are added)
#   launch.sh --stop  stop the web app
set -u
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="$APP_DIR/.venv/bin/wouldpay"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/wouldpay"
mkdir -p "$DATA"
PORT="$(grep -E '^port *=' "${XDG_CONFIG_HOME:-$HOME/.config}/wouldpay/config.toml" 2>/dev/null | head -1 | sed -E 's/[^0-9]//g')"
PORT="${PORT:-8765}"
URL="http://127.0.0.1:$PORT/"

if [ "${1:-}" = "--stop" ]; then
  "$BIN" stop
  command -v notify-send >/dev/null && notify-send "WouldPay" "Stopped."
  exit 0
fi

is_up() {
  "$APP_DIR/.venv/bin/python" -c "import sys, urllib.request; urllib.request.urlopen(sys.argv[1], timeout=1)" "$URL" >/dev/null 2>&1
}

MODE="ui"
[ "${WOULDPAY_DEV:-0}" = "1" ] && MODE="dev"

# In dev mode, an app that was started without auto-reload is replaced with a dev-mode one.
PID="$(cat "$DATA/ui.pid" 2>/dev/null || true)"
if [ "$MODE" = "dev" ] && is_up && [ -n "$PID" ] && ! tr '\0' ' ' <"/proc/$PID/cmdline" 2>/dev/null | grep -q ' dev '; then
  "$BIN" stop >/dev/null
  for _ in $(seq 1 20); do
    is_up || break
    sleep 0.5
  done
fi

if ! is_up; then
  nohup "$BIN" "$MODE" --no-browser --port "$PORT" >"$DATA/ui.log" 2>&1 &
  for _ in $(seq 1 60); do
    sleep 0.5
    is_up && break
  done
fi

if is_up; then
  xdg-open "$URL" >/dev/null 2>&1 &
else
  command -v notify-send >/dev/null && notify-send "WouldPay" "Could not start. See $DATA/ui.log"
  exit 1
fi
