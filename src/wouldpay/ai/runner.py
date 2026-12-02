"""Run an AI through its official command-line tool, locked down.

Your Claude, ChatGPT (Codex) or Gemini subscription only works inside those companies' own apps, so the web app
asks their CLI to do the work in the background. Each CLI is started:
  * in an empty temporary folder,
  * with tools / file editing / commands turned off where the CLI allows it,
  * with a time limit,
and the prompt marks Reddit text as untrusted data.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile

DEFAULT_COMMANDS: dict[str, list[str]] = {
    # -p = answer once and exit. --tools "" disables every built-in tool. --strict-mcp-config with no
    # config loads no MCP servers.
    "claude": ["claude", "-p", "--output-format", "text", "--tools", "", "--strict-mcp-config"],
    # read-only sandbox, no network for commands, prompt read from stdin ("-").
    "codex": ["codex", "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--color", "never", "-"],
    # prompt arrives on stdin; -p adds a short instruction. Non-interactive mode refuses tools that need approval.
    "gemini": ["gemini", "--approval-mode", "default", "-p", "Follow the instructions given on standard input."],
}

PROVIDER_NAMES = {"claude": "Claude Code", "codex": "Codex CLI (ChatGPT)", "gemini": "Gemini CLI", "copy": "Copy to AI"}


class AIError(Exception):
    pass


def _bundled_claude() -> str | None:
    """The Claude desktop app ships its own Claude Code CLI; use the newest one if `claude` is not on PATH."""
    from pathlib import Path

    found = sorted(Path.home().glob(".config/Claude/claude-code/*/*/claude"), key=lambda p: p.stat().st_mtime)
    return str(found[-1]) if found else None


def resolve(provider: str, overrides: dict[str, list[str]] | None = None) -> list[str] | None:
    """The command to run, with the program resolved to a full path, or None if it cannot be found."""
    cmd = (overrides or {}).get(provider) or DEFAULT_COMMANDS.get(provider)
    if not cmd:
        return None
    exe = shutil.which(cmd[0])
    if exe is None and provider == "claude" and cmd[0] == "claude":
        exe = _bundled_claude()
    if exe is None and os.path.exists(f"/snap/bin/{cmd[0]}"):
        exe = f"/snap/bin/{cmd[0]}"
    return [exe, *cmd[1:]] if exe else None


def available(provider: str, overrides: dict[str, list[str]] | None = None) -> bool:
    return resolve(provider, overrides) is not None


def detect_providers(overrides: dict[str, list[str]] | None = None) -> dict[str, bool]:
    return {p: available(p, overrides) for p in DEFAULT_COMMANDS}


def run(provider: str, prompt: str, timeout: int = 240, overrides: dict[str, list[str]] | None = None) -> str:
    if not ((overrides or {}).get(provider) or DEFAULT_COMMANDS.get(provider)):
        raise AIError(f"Unknown AI provider '{provider}'. Use claude, codex or gemini.")
    cmd = resolve(provider, overrides)
    if cmd is None:
        raise AIError(f"{PROVIDER_NAMES.get(provider, provider)} is not installed or not on PATH.")
    with tempfile.TemporaryDirectory(prefix="wouldpay-ai-") as empty_dir:
        try:
            proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout,
                                  cwd=empty_dir)
        except subprocess.TimeoutExpired as exc:
            raise AIError(f"{PROVIDER_NAMES.get(provider, provider)} took longer than {timeout} s.") from exc
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[-600:]
        if re.search(r"not logged in|/login|please log ?in|authenticat|sign in", err, re.I):
            raise AIError(f"{PROVIDER_NAMES.get(provider, provider)} is installed but not signed in. Open a terminal, run "
                          f"`{cmd[0]}` once and sign in with your subscription, then try again.")
        raise AIError(f"{PROVIDER_NAMES.get(provider, provider)} failed (exit {proc.returncode}): {err}")
    return proc.stdout.strip()


def parse_json(text: str):
    """Pull the JSON object or array out of a model reply (tolerates code fences and chatter)."""
    text = re.sub(r"```(?:json)?", "", text)
    obj, arr = text.find("{"), text.find("[")
    if arr != -1 and (obj == -1 or arr < obj) and text.rfind("]") > arr:
        try:
            return json.loads(text[arr:text.rfind("]") + 1])
        except json.JSONDecodeError:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        raise AIError("The AI reply did not contain JSON.")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise AIError(f"Could not read the AI reply as JSON: {exc}") from exc
