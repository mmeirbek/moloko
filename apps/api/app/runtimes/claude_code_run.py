"""A task run by Claude Code with the owner's Claude subscription (issue #63): when the run's
model is a Claude Code model (provider kind ``claude_code``), the agent's task goes to the
`claude-code` service instead of moloko's own loop. Claude Code works in the task's workspace
with its own tools inside its container; moloko shows each step in the task's chat, keeps its
usage, its session (to go on with the owner's notes) and its final answer.

Like Codex, Claude Code acts inside its container — the isolation boundary — not through
app/tools/runner.py, so its actions are records here (``agent.codex_step`` with
``runtime: "claude_code"``: the task page renders both CLIs' steps one way), not tool calls.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from contextlib import aclosing
from typing import TYPE_CHECKING, Any

from app.claude_code.client import PROVIDER, ClaudeCodeClient
from app.providers.base import ProviderError, Usage
from app.runtimes.cli_run import (
    EXCERPT,
    emit_step,
    first_prompt,
    guarded,
    open_cli_turn,
    record_usage,
    save_state,
    session_started,
    skills_section,
    start_task_service,
    take_notes,
    turn_pictures,
)
from app.services import agent_github, task_plan
from app.services.workspaces import workspace_for_task

if TYPE_CHECKING:
    from app.runtimes.base import RunContext
    from app.runtimes.native import NativeRuntime, RunSetup

_FILES = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
_SEARCH = {"WebSearch": "query", "WebFetch": "url"}
# Claude Code's own todo list becomes the task's checklist (services/task_plan.py), not a step.
_TODO = "TodoWrite"
_TODO_STATUS = {"pending": "pending", "in_progress": "in_progress", "completed": "done"}
# What names a tool's call best, for the tools whose input has no command, path or query.
_TITLE_KEYS = ("command", "file_path", "notebook_path", "path", "pattern", "description", "url")


def task_prompt(system: str, prompt: str) -> str:
    """Our instructions (role, memory fenced as data, the owner's address) go first, then the
    task — the same as for Codex; Claude Code keeps its own system prompt."""
    return (
        f"{system}\n\nYou work in the current folder: it is this task's workspace. Write in "
        f"the owner's language when you report.\n\n---\n\n{prompt}"
    )


def _text(content: Any) -> str:
    """A tool result's text: a string, or a list of text blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(b.get("text", "")) for b in content if isinstance(b, dict) and b.get("text")
        )
    return ""


def checklist_of(args: dict[str, Any]) -> list[dict[str, str]]:
    """TodoWrite's ``todos`` ([{content, status, activeForm}]) as the task's checklist."""
    todos = args.get("todos")
    if not isinstance(todos, list):
        return []
    return task_plan.clamp(
        (str(t.get("content", "")), _TODO_STATUS.get(str(t.get("status")), ""))
        for t in todos
        if isinstance(t, dict)
    )


def _diff(name: str, args: dict[str, Any]) -> str:
    """A file change as the chat shows it: removed lines with «- », added ones with «+ »
    (an Edit's old and new text, each edit of a MultiEdit, the start of a Write)."""

    def mark(text: Any, sign: str) -> list[str]:
        return [f"{sign} {line}" for line in str(text or "").split("\n")]

    if name == "Edit":
        lines = mark(args.get("old_string"), "-") + mark(args.get("new_string"), "+")
    elif name == "MultiEdit" and isinstance(args.get("edits"), list):
        lines = []
        for edit in args["edits"]:
            if isinstance(edit, dict):
                lines += mark(edit.get("old_string"), "-") + mark(edit.get("new_string"), "+")
    elif name == "Write":
        lines = mark(args.get("content"), "+")
    else:
        return ""
    return "\n".join(lines)[:EXCERPT]


def step_of(name: str, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """What one finished tool call of Claude Code shows in the task's chat."""
    ok = not result.get("is_error")
    output = _text(result.get("content"))[-EXCERPT:]
    if name == "Bash":
        return {
            "runtime": PROVIDER,
            "kind": "command",
            "title": str(args.get("command", ""))[:300],
            "detail": output,
            "ok": ok,
        }
    if name in _FILES:
        path = str(args.get("file_path") or args.get("notebook_path") or "")
        return {
            "runtime": PROVIDER,
            "kind": "files",
            "title": f"{name.lower()} {path}".strip()[:300],
            "detail": _diff(name, args) if ok else output,
            "ok": ok,
        }
    if name in _SEARCH:
        return {
            "runtime": PROVIDER,
            "kind": "search",
            "title": str(args.get(_SEARCH[name], ""))[:300],
            "ok": ok,
        }
    what = next((str(args[k]) for k in _TITLE_KEYS if args.get(k)), "")
    return {
        "runtime": PROVIDER,
        "kind": "tool",
        "title": f"{name} {what}".strip()[:300],
        "detail": output,
        "ok": ok,
    }


class StreamReader:
    """Claude Code's stream-json, read event by event: each ``tool_use`` waits for its
    ``tool_result`` and then becomes one step; the assistant's text becomes a message; a
    TodoWrite becomes the task's checklist at once."""

    def __init__(self) -> None:
        self.calls: dict[str, tuple[str, dict[str, Any]]] = {}
        self.session_id: str | None = None
        self.result: dict[str, Any] | None = None
        self.last_text = ""

    def feed(self, event: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
        """What to show for one event: ("message", {"text"}), ("step", {...}) and
        ("checklist", {"items"}) items."""
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init" and event.get("session_id"):
            self.session_id = str(event["session_id"])
            return []
        if kind == "result":
            self.result = event
            return []
        message = event.get("message")
        blocks = message.get("content") if isinstance(message, dict) else None
        if not isinstance(blocks, list):
            return []
        shown: list[tuple[str, dict[str, Any]]] = []
        for block in blocks:
            if not isinstance(block, dict):
                continue
            if kind == "assistant" and block.get("type") == "text" and block.get("text"):
                self.last_text = str(block["text"])
                shown.append(("message", {"text": self.last_text}))
            elif kind == "assistant" and block.get("type") == "tool_use" and block.get("id"):
                args = block.get("input")
                args = args if isinstance(args, dict) else {}
                if block.get("name") == _TODO:
                    shown.append(("checklist", {"items": checklist_of(args)}))
                    continue
                self.calls[str(block["id"])] = (str(block.get("name", "")), args)
            elif kind == "user" and block.get("type") == "tool_result":
                call = self.calls.pop(str(block.get("tool_use_id", "")), None)
                if call is not None:
                    shown.append(("step", step_of(call[0], call[1], block)))
        return shown


def failure(message: str, status: Any = None) -> ProviderError:
    """Claude Code's own error, in the kinds the task's error shows."""
    low = message.lower()
    if status == 429 or "usage limit" in low or "rate limit" in low or "limit reached" in low:
        return ProviderError("rate_limited", message[:300], provider=PROVIDER)
    if status in (401, 403) or "authenticat" in low or "login" in low or "oauth" in low:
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
    runtime: NativeRuntime,
    ctx: RunContext,
    setup: RunSetup,
    system: str,
    prompt: str,
    pictures: Sequence[str] = (),
) -> str:
    async with ctx.sessionmaker() as db:
        workspace = await workspace_for_task(db, ctx.settings, ctx.task_id)
        await db.commit()
        github = await agent_github.for_task(db, ctx.settings, ctx.user_id)
    session_id: str | None = (setup.run.state or {}).get("claude_session_id")
    steps = setup.steps
    final = ""
    skills = await skills_section(ctx, setup, workspace.id)
    task = task_prompt(f"{system}{skills}\n\n{github.instruction}", prompt)
    text = await first_prompt(ctx, setup, session_id, task)
    if text != task:
        pictures = ()  # going on after a cut-off turn: the session has them already
    service = await start_task_service(
        ctx, "claude-code", workspace.id, ClaudeCodeClient(ctx.settings), provider=PROVIDER
    )
    client = service.client
    started = time.monotonic()

    def elapsed() -> float:
        return setup.elapsed + time.monotonic() - started

    try:
        while True:
            await runtime._ensure_working(ctx)
            images = await turn_pictures(ctx, workspace.id, pictures)
            await open_cli_turn(ctx, setup, text, images, cli=PROVIDER, session=session_id)
            reader = StreamReader()
            # a fresh task key for each CLI turn: moloko's tools, and git when GitHub is on
            git, mcp = agent_github.turn_remotes(
                ctx.settings, agent_github.TaskKey(ctx.user_id, ctx.task_id, ctx.run_id), github
            )
            exit_code: int | None = None
            stderr = ""
            events = client.run(
                cwd=str(workspace.id),
                prompt=text,
                model=setup.target.model,
                session_id=session_id,
                images=images,
                mcp=mcp,
                git=git,
                git_user=github.login,
            )
            # Closed at once when we leave (a stop, a pause, the time limit): the service ends
            # Claude Code as soon as the connection closes.
            async with aclosing(events):
                async for event in guarded(ctx, events):
                    kind = event.get("type")
                    if kind == "moloko.refused":
                        raise ProviderError(
                            "auth_failed", str(event.get("message")), provider=PROVIDER
                        )
                    if kind == "moloko.exit":
                        exit_code = int(event.get("code") or 0)
                        stderr = str(event.get("stderr") or "")
                        continue
                    for what, payload in reader.feed(event):
                        if what == "checklist":
                            await task_plan.save_checklist(
                                ctx.sessionmaker, ctx.task_id, payload["items"]
                            )
                            continue
                        steps += 1
                        if what == "message":
                            message = {"step": steps, "text": payload["text"][:EXCERPT]}
                            await emit_step(ctx, steps, "agent.message", message, elapsed=elapsed())
                        else:
                            step = {"step": steps, **payload}
                            await emit_step(ctx, steps, "agent.codex_step", step, elapsed=elapsed())
                    if kind == "system" and reader.session_id and reader.session_id != session_id:
                        session_id = reader.session_id
                        await session_started(ctx, "claude_session_id", session_id)
            result = reader.result
            if result is None:
                raise failure(
                    stderr.strip().splitlines()[-1]
                    if stderr.strip()
                    else f"Claude Code exited ({exit_code})"
                )
            await record_usage(
                ctx, setup, usage_of(result.get("usage") or {}), finish=not result.get("is_error")
            )
            await runtime._snapshot(ctx, "turn")
            if result.get("is_error"):
                raise failure(
                    str(result.get("result") or "Claude Code failed"),
                    result.get("api_error_status"),
                )
            final = str(result.get("result") or reader.last_text)
            # The owner wrote while Claude Code worked: it goes on in the same session with them.
            notes, pictures = await take_notes(ctx)
            if not notes:
                break
            text = notes
    finally:  # also when stopped, paused or failed: the time it ran counts
        await save_state(ctx, {"elapsed_seconds": elapsed()})
        await service.stop()
    return final
