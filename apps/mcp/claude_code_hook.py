# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.28"]
# ///
"""Claude Code hook: at the end of a session, send its tail to moloko, which writes a short
work-log note (decisions, what is left) into the project's memory (claude-mem idea).

Install in ~/.claude/settings.json:
    {"hooks": {"SessionEnd": [{"hooks": [{"type": "command",
        "command": "MOLOKO_URL=https://… MOLOKO_TOKEN=mlk_… uv run --script /path/to/claude_code_hook.py"}]}]}}

The hook reads Claude Code's JSON on stdin (``transcript_path``, ``cwd``), keeps the last
~20 000 characters of user and assistant text (no tool output), and never blocks the session:
any error is ignored.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

import httpx

MAX_CHARS = 20_000


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def transcript_tail(path: pathlib.Path) -> str:
    lines: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(raw)
        except json.JSONDecodeError:
            continue
        message = entry.get("message") if isinstance(entry, dict) else None
        if not isinstance(message, dict) or message.get("role") not in ("user", "assistant"):
            continue
        text = _text(message.get("content")).strip()
        if text:
            lines.append(f"{message['role']}: {text}")
    return "\n".join(lines)[-MAX_CHARS:]


def main() -> None:
    url, token = os.environ.get("MOLOKO_URL", "").rstrip("/"), os.environ.get("MOLOKO_TOKEN", "")
    if not url or not token:
        return
    event = json.loads(sys.stdin.read() or "{}")
    path = pathlib.Path(event.get("transcript_path") or "")
    if not path.is_file():
        return
    tail = transcript_tail(path)
    if len(tail) < 200:  # nothing worth a note
        return
    project = pathlib.Path(event.get("cwd") or ".").name or None
    httpx.post(
        f"{url}/api/v1/ide/session",
        json={"transcript": tail, "project": project},
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 — a hook must never break the session
        pass
