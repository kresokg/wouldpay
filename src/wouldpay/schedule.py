"""Optional automatic daily refresh, using a systemd user timer (Ubuntu). Off by default."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

NAME = "wouldpay-refresh"


def unit_dir() -> Path:
    """Folder for systemd user units (honours XDG_CONFIG_HOME)."""
    base = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
    return Path(base) / "systemd" / "user"


def command() -> str:
    """Command the timer runs; --notify-watch sends a desktop notification for watch-word matches."""
    exe = shutil.which("wouldpay") or str(Path.home() / ".local/bin/wouldpay")
    return f"{exe} refresh --notify-watch"


def unit_files(at: str) -> dict[str, str]:
    """The .service and .timer files for a daily run at `at` (HH:MM). Raises ValueError for a bad time.

    Persistent=true runs a missed refresh after the PC wakes; a random delay of up to 2 min spreads the load.
    """
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
        raise ValueError("Time must look like 08:00 (24-hour clock).")
    service = (f"[Unit]\nDescription=WouldPay daily refresh\n\n[Service]\nType=oneshot\nExecStart={command()}\n"
               "Nice=10\n")
    timer = (f"[Unit]\nDescription=WouldPay daily refresh at {at}\n\n[Timer]\nOnCalendar=*-*-* {at}:00\n"
             "Persistent=true\nRandomizedDelaySec=120\n\n[Install]\nWantedBy=timers.target\n")
    return {f"{NAME}.service": service, f"{NAME}.timer": timer}


def _systemctl(*args: str) -> tuple[bool, str]:
    if not shutil.which("systemctl"):
        return False, "systemctl was not found, so the daily refresh cannot be scheduled on this system."
    r = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, check=False)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def enable(at: str) -> str:
    """Write the units and start the timer. Returns a message for the user."""
    folder = unit_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in unit_files(at).items():
        (folder / name).write_text(text, encoding="utf-8")
    ok, msg = _systemctl("daemon-reload")
    if ok:
        ok, msg = _systemctl("enable", "--now", f"{NAME}.timer")
    return f"Daily refresh is on at {at}." if ok else f"Could not turn on the daily refresh: {msg}"


def disable() -> str:
    """Stop the timer and delete its unit files. Safe to call when it is already off."""
    _systemctl("disable", "--now", f"{NAME}.timer")
    for name in (f"{NAME}.service", f"{NAME}.timer"):
        (unit_dir() / name).unlink(missing_ok=True)
    _systemctl("daemon-reload")
    return "Daily refresh is off."


def status() -> str:
    """"off", "on", or "set up but not active" when the unit files exist but the timer is not running."""
    if not (unit_dir() / f"{NAME}.timer").exists():
        return "off"
    ok, _ = _systemctl("is-active", f"{NAME}.timer")
    return "on" if ok else "set up but not active"
