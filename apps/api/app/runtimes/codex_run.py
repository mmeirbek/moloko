"""A task run by Codex (owner's decision 2026-11-04: Codex with the ChatGPT sign-in, for coding):
when the run's model is a Codex model (provider kind ``codex``), the agent's task goes to the
`codex` service instead of moloko's own loop. Codex works in the task's workspace with its own
tools (commands, file edits) inside its container; moloko shows each of its steps in the task's
chat, keeps its usage, its thread (to go on with the owner's notes) and its final answer.

Codex acts inside the codex container — the isolation boundary — not through
app/tools/runner.py, so its actions are records here (``agent.codex_step``), not tool calls.
GitHub reaches it the way it reaches Claude Code (services/agent_github.py): git through
moloko's proxy and moloko's GitHub tools over MCP, with a short-lived task key per turn; the
GitHub token never reaches the codex service.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from contextlib import aclosing
from typing import TYPE_CHECKING, Any

from app.codex.client import CodexClient
from app.providers.base import ProviderError, Usage
from app.runtimes.cli_run import (
    EXCERPT,
    drop_notes,
    emit_step,
    first_prompt,
    guarded,
    open_cli_turn,
    peek_notes,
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


STEER_EVERY_SECONDS = 2.0  # how often a running turn looks for the owner's new notes


def codex_prompt(system: str, task_prompt: str) -> str:
    """Codex has its own instructions; ours (role, memory fenced as data, the owner's address)
    go first in its prompt, then the task."""
    return (
        f"{system}\n\nYou work in the current folder: it is this task's workspace. Write in "
        f"the owner's language when you report.\n\n---\n\n{task_prompt}"
    )


def step_of(item: dict[str, Any]) -> dict[str, Any] | None:
    """What one finished Codex item shows in the task's chat (None: nothing to show)."""
    kind = item.get("type")
    if kind == "command_execution":
        code = item.get("exit_code")
        return {
            "kind": "command",
            "title": str(item.get("command", ""))[:300],
            "detail": str(item.get("aggregated_output", ""))[-EXCERPT:],
            "ok": code == 0,
            "exit_code": code,
        }
    if kind == "file_change":
        changes = item.get("changes") or []
        files = [f"{c.get('kind', '')} {c.get('path', '')}".strip() for c in changes][:50]
        return {
            "kind": "files",
            "title": ", ".join(files)[:300],
            "detail": "\n".join(files),
            "ok": item.get("status") != "failed",
        }
    if kind == "web_search":
        return {"kind": "search", "title": str(item.get("query", ""))[:300], "ok": True}
    if kind == "mcp_tool_call":
        return {
            "kind": "tool",
            "title": f"{item.get('server', '')}.{item.get('tool', '')}",
            "ok": item.get("status") != "failed",
        }
    if kind == "error":
        return {"kind": "error", "title": str(item.get("message", ""))[:300], "ok": False}
    return None


# Codex's plan (its update_plan tool) becomes the task's checklist (services/task_plan.py):
# from the app-server as ``moloko.plan`` (codex_service), from `codex exec --json` as a
# ``todo_list`` item, which knows only done or not.
_PLAN_STATUS = {
    "pending": "pending",
    "inProgress": "in_progress",
    "in_progress": "in_progress",
    "completed": "done",
}


def checklist_of(event: dict[str, Any]) -> list[dict[str, str]] | None:
    """The checklist one Codex event carries (None: it carries none)."""
    if event.get("type") == "moloko.plan" and isinstance(event.get("plan"), list):
        steps = [s for s in event["plan"] if isinstance(s, dict)]
        return task_plan.clamp(
            (str(s.get("step", "")), _PLAN_STATUS.get(str(s.get("status")), "")) for s in steps
        )
    item = event.get("item")
    if (
        event.get("type") in ("item.started", "item.updated", "item.completed")
        and isinstance(item, dict)
        and item.get("type") == "todo_list"
        and isinstance(item.get("items"), list)
    ):
        todos = [t for t in item["items"] if isinstance(t, dict)]
        return task_plan.clamp(
            (str(t.get("text", "")), "done" if t.get("completed") else "pending") for t in todos
        )
    return None


def failure(message: str) -> ProviderError:
    """Codex's own error, in the kinds the task's error shows."""
    low = message.lower()
    if "usage limit" in low or "rate limit" in low or "429" in low:
        return ProviderError("rate_limited", message[:300], provider="codex")
    if "login" in low or "401" in low or "unauthorized" in low or "sign in" in low:
        return ProviderError("auth_failed", message[:300], provider="codex")
    return ProviderError("unavailable", message[:300], provider="codex")


async def run_with_codex(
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
    thread_id: str | None = (setup.run.state or {}).get("codex_thread_id")
    steps = setup.steps
    final = ""
    skills = await skills_section(ctx, setup, workspace.id)
    task = codex_prompt(f"{system}{skills}\n\n{github.instruction}", prompt)
    text = await first_prompt(ctx, setup, thread_id, task)
    if text != task:
        pictures = ()  # going on after a cut-off turn: the thread has them already
    service = await start_task_service(
        ctx, "codex", workspace.id, CodexClient(ctx.settings), provider="codex"
    )
    client = service.client
    started = time.monotonic()

    def elapsed() -> float:
        return setup.elapsed + time.monotonic() - started

    try:
        while True:
            await runtime._ensure_working(ctx)
            images = await turn_pictures(ctx, workspace.id, pictures)
            await open_cli_turn(ctx, setup, text, images, cli="codex", session=thread_id)
            # a fresh task key for each CLI turn: moloko's tools, and git when GitHub is on
            git, mcp = agent_github.turn_remotes(
                ctx.settings, agent_github.TaskKey(ctx.user_id, ctx.task_id, ctx.run_id), github
            )
            completed = False
            exit_code: int | None = None
            stderr = ""
            steered_at = 0.0
            events = client.run(
                cwd=str(workspace.id),
                prompt=text,
                model=setup.target.model,
                thread_id=thread_id,
                images=images,
                mcp=mcp,
                git=git,
                git_user=github.login,
            )
            # Closed at once when we leave (a stop, a pause, the time limit): the service
            # interrupts Codex's turn as soon as the connection closes.
            async with aclosing(events):
                async for event in guarded(ctx, events):
                    kind = event.get("type")
                    if thread_id and time.monotonic() - steered_at >= STEER_EVERY_SECONDS:
                        # The owner wrote while Codex works: into the running turn (app-server).
                        steered_at = time.monotonic()
                        count, note = await peek_notes(ctx)
                        if count and await client.steer(thread_id, note):
                            await drop_notes(ctx, count)
                    if (checklist := checklist_of(event)) is not None:
                        await task_plan.save_checklist(ctx.sessionmaker, ctx.task_id, checklist)
                    elif kind == "thread.started" and event.get("thread_id"):
                        thread_id = str(event["thread_id"])
                        await session_started(ctx, "codex_thread_id", thread_id)
                    elif kind == "item.completed" and isinstance(event.get("item"), dict):
                        item = event["item"]
                        if item.get("type") == "agent_message" and item.get("text"):
                            final = str(item["text"])
                            steps += 1
                            message = {"step": steps, "text": final[:EXCERPT]}
                            await emit_step(ctx, steps, "agent.message", message, elapsed=elapsed())
                        elif (shown := step_of(item)) is not None:
                            steps += 1
                            step = {"step": steps, **shown}
                            await emit_step(ctx, steps, "agent.codex_step", step, elapsed=elapsed())
                    elif kind == "turn.completed":
                        completed = True
                        await _usage(ctx, setup, event.get("usage") or {})
                        await runtime._snapshot(ctx, "turn")
                    elif kind in ("turn.failed", "error"):
                        error = event.get("error") if kind == "turn.failed" else event
                        raise failure(str((error or {}).get("message", "Codex failed")))
                    elif kind == "moloko.exit":
                        exit_code = int(event.get("code") or 0)
                        stderr = str(event.get("stderr") or "")
            if not completed:
                raise failure(
                    stderr.strip().splitlines()[-1]
                    if stderr.strip()
                    else f"Codex exited ({exit_code})"
                )
            # The owner wrote while Codex worked: it goes on in the same thread with the notes.
            notes, pictures = await take_notes(ctx)
            if not notes:
                break
            text = notes
    finally:  # also when stopped, paused or failed: the time it ran counts
        await save_state(ctx, {"elapsed_seconds": elapsed()})
        await service.stop()
    return final


async def _usage(ctx: RunContext, setup: RunSetup, raw: dict[str, Any]) -> None:
    """Tokens of one Codex turn: counted like any model call (the plan's own limits, no price)."""
    usage = Usage(
        input_tokens=int(raw.get("input_tokens") or 0),
        output_tokens=int(raw.get("output_tokens") or 0)
        + int(raw.get("reasoning_output_tokens") or 0),
    )
    await record_usage(ctx, setup, usage)
