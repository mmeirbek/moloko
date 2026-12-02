"""A task run by Claude Code (owner's decision 2026-12-02: Claude Code with the owner's own Claude
subscription): when the run's model is a Claude Code model (provider kind ``claude_code``), the
agent's task goes to the `claude-code` service instead of moloko's own loop. Claude Code works in
the task's workspace with its own tools inside its container; moloko shows each of its steps in
the task's chat (``agent.cli_step``), keeps its usage, its session (to go on with the owner's
notes) and its final answer.

Like Codex, Claude Code acts inside its container — the isolation boundary — not through
app/tools/runner.py, so its actions are records here, not tool calls.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from app.claude_code.client import PROVIDER, ClaudeCodeClient
from app.providers.base import ProviderError, Usage
from app.runtimes.cli_common import emit_step, record_usage, save_state, take_notes
from app.services.workspaces import workspace_for_task

if TYPE_CHECKING:
    from app.runtimes.base import RunContext
    from app.runtimes.native import NativeRuntime, RunSetup

EXCERPT = 2000
_FILES = ("Edit", "MultiEdit", "Write", "NotebookEdit")
_QUIET = ("TodoWrite",)  # its own planning notes: not a step the owner needs to see


def claude_prompt(system: str, task_prompt: str) -> str:
    """Claude Code has its own instructions; ours (role, memory fenced as data, the owner's
    address) go first in its prompt, then the task."""
    return (
        f"{system}\n\nYou work in the current folder: it is this task's workspace. Write in "
        f"the owner's language when you report.\n\n---\n\n{task_prompt}"
    )


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        ).strip()
    return ""


def step_of(tool: dict[str, Any], result: dict[str, Any]) -> dict[str, Any] | None:
    """What one finished tool use shows in the task's chat (None: nothing to show)."""
    name = str(tool.get("name", ""))
    raw = tool.get("input")
    args: dict[str, Any] = raw if isinstance(raw, dict) else {}
    ok = not result.get("is_error")
    output = _text_of(result.get("content"))
    if name in _QUIET:
        return None
    if name == "Bash":
        return {
            "kind": "command",
            "title": str(args.get("command", ""))[:300],
            "detail": output[-EXCERPT:],
            "ok": ok,
            "exit_code": None,
        }
    if name in _FILES:
        path = str(args.get("file_path") or args.get("notebook_path") or "")
        return {"kind": "files", "title": f"{name.lower()} {path}"[:300], "detail": path, "ok": ok}
    if name in ("WebSearch", "WebFetch"):
        return {
            "kind": "search",
            "title": str(args.get("query") or args.get("url") or "")[:300],
            "ok": ok,
        }
    target = args.get("file_path") or args.get("pattern") or args.get("path") or ""
    return {"kind": "tool", "title": f"{name} {target}".strip()[:300], "ok": ok}


def failure(message: str) -> ProviderError:
    """Claude Code's own error, in the kinds the task's error shows."""
    low = message.lower()
    if "limit" in low or "429" in low or "overloaded" in low:
        return ProviderError("rate_limited", message[:300], provider=PROVIDER)
    if "login" in low or "401" in low or "unauthorized" in low or "sign in" in low:
        return ProviderError("auth_failed", message[:300], provider=PROVIDER)
    return ProviderError("unavailable", message[:300], provider=PROVIDER)


def usage_of(raw: dict[str, Any]) -> Usage:
    return Usage(
        input_tokens=int(raw.get("input_tokens") or 0),
        output_tokens=int(raw.get("output_tokens") or 0),
        cache_write_tokens=int(raw.get("cache_creation_input_tokens") or 0),
        cache_read_tokens=int(raw.get("cache_read_input_tokens") or 0),
    )


async def run_with_claude_code(
    runtime: NativeRuntime, ctx: RunContext, setup: RunSetup, system: str, prompt: str
) -> str:
    client = ClaudeCodeClient(ctx.settings)
    async with ctx.sessionmaker() as db:
        workspace = await workspace_for_task(db, ctx.settings, ctx.task_id)
        await db.commit()
    session_id: str | None = (setup.run.state or {}).get("claude_session_id")
    steps = setup.steps
    final = ""
    text = claude_prompt(system, prompt)
    started = time.monotonic()
    while True:
        await runtime._ensure_working(ctx)
        result: dict[str, Any] | None = None
        exit_code: int | None = None
        stderr = ""
        pending: dict[str, dict[str, Any]] = {}
        async for event in client.run(
            cwd=str(workspace.id), prompt=text, model=setup.target.model, session_id=session_id
        ):
            await ctx.control.check()  # pause / stop: leaving the stream ends Claude Code
            kind = event.get("type")
            if event.get("session_id") and event.get("session_id") != session_id:
                session_id = str(event["session_id"])
                await save_state(ctx, {"claude_session_id": session_id})
            message = event.get("message") if isinstance(event.get("message"), dict) else {}
            blocks = [b for b in (message or {}).get("content") or [] if isinstance(b, dict)]
            if kind == "assistant":
                for block in blocks:
                    if block.get("type") == "tool_use" and block.get("id"):
                        pending[str(block["id"])] = block
                    elif block.get("type") == "text" and str(block.get("text", "")).strip():
                        final = str(block["text"])
                        steps += 1
                        await emit_step(
                            ctx, steps, "agent.message", {"step": steps, "text": final[:EXCERPT]}
                        )
            elif kind == "user":
                for block in blocks:
                    tool = pending.pop(str(block.get("tool_use_id", "")), None)
                    if block.get("type") == "tool_result" and tool is not None:
                        shown = step_of(tool, block)
                        if shown is not None:
                            steps += 1
                            await emit_step(
                                ctx,
                                steps,
                                "agent.cli_step",
                                {"step": steps, "cli": PROVIDER, **shown},
                            )
            elif kind == "result":
                result = event
                await record_usage(ctx, setup, usage_of(event.get("usage") or {}))
            elif kind == "moloko.exit":
                exit_code = int(event.get("code") or 0)
                stderr = str(event.get("stderr") or "")
        if result is None:
            last = stderr.strip().splitlines()[-1] if stderr.strip() else ""
            raise failure(last or f"Claude Code exited ({exit_code})")
        if result.get("is_error") or result.get("subtype") != "success":
            errors = result.get("errors") or [result.get("result") or result.get("subtype")]
            raise failure("; ".join(str(e) for e in errors if e) or "Claude Code failed")
        final = str(result.get("result") or final)
        # The owner wrote while Claude Code worked: it goes on in the same session.
        notes = await take_notes(ctx)
        if not notes:
            break
        text = notes
    await save_state(ctx, {"elapsed_seconds": setup.elapsed + time.monotonic() - started})
    return final
