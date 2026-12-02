#!/usr/bin/env bash
# Install wouldpay for the current user on Ubuntu and add a desktop shortcut.
# Usage:  ./scripts/install.sh          (re-run any time to update)
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for candidate in python3.14 python3.13 python3.12 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
  done
fi
echo "Using $($PY --version) from $(command -v "$PY")"

echo "1/4 Creating virtual environment in $APP_DIR/.venv"
"$PY" -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/python" -m pip install --quiet --upgrade pip
echo "2/4 Installing wouldpay and its libraries (httpx, nicegui, mcp)"
"$APP_DIR/.venv/bin/python" -m pip install --quiet -e "$APP_DIR"

echo "3/4 Adding the 'wouldpay' command to ~/.local/bin"
mkdir -p "$HOME/.local/bin"
ln -sf "$APP_DIR/.venv/bin/wouldpay" "$HOME/.local/bin/wouldpay"
chmod +x "$APP_DIR/scripts/launch.sh"

echo "4/4 Creating the desktop shortcut"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
mkdir -p "$ICON_DIR" "$HOME/.local/share/applications"
cp "$APP_DIR/src/wouldpay/ui/static/icon.svg" "$ICON_DIR/wouldpay.svg"
DESKTOP_FILE="$HOME/.local/share/applications/wouldpay.desktop"
cat > "$DESKTOP_FILE" <<DESKTOP
[Desktop Entry]
Type=Application
Name=WouldPay
Comment=Find software ideas people would pay for
Exec=$APP_DIR/scripts/launch.sh
Icon=$ICON_DIR/wouldpay.svg
Terminal=false
Categories=Utility;Development;
StartupNotify=false
Actions=Stop;

[Desktop Action Stop]
Name=Stop WouldPay
Exec=$APP_DIR/scripts/launch.sh --stop
DESKTOP
chmod +x "$DESKTOP_FILE"
update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESKTOP_DIR" ]; then
  cp "$DESKTOP_FILE" "$DESKTOP_DIR/wouldpay.desktop"
  chmod +x "$DESKTOP_DIR/wouldpay.desktop"
  # Mark as trusted so GNOME allows launching it with one click.
  gio set "$DESKTOP_DIR/wouldpay.desktop" metadata::trusted true >/dev/null 2>&1 || true
fi

"$APP_DIR/.venv/bin/wouldpay" init-config >/dev/null || true
echo
echo "Done. Open 'WouldPay' from your desktop or app menu (you can pin it to the dock)."
echo "If ~/.local/bin is new, log out and back in once so the 'wouldpay' command is found."
