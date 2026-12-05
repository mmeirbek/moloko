"""Who carries out a run's turns. The native runtime prepares a run (agent, task, prompt,
limits) and then hands it to the first driver that ``drives`` the run's model; with none,
its own model + tools loop runs it. A driver is an adapter: provider-specific code (Codex,
Claude Code) lives in drivers, never in the runtime (invariant 7).

Idea from T3 Code's provider adapters: orchestration asks adapters what they can do and never
branches on provider names.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from app.providers.gateway import ModelTarget

if TYPE_CHECKING:
    from app.runtimes.base import RunContext
    from app.runtimes.native import NativeRuntime, RunSetup


class TurnDriver(Protocol):
    def drives(self, target: ModelTarget) -> bool:
        """True when this driver runs tasks for this model."""

    async def run(
        self,
        runtime: NativeRuntime,
        ctx: RunContext,
        setup: RunSetup,
        system: str,
        prompt: str,
        pictures: Sequence[str] = (),
    ) -> str:
        """Carry out the task; return the final answer. Raise to fail the run. ``pictures``:
        the owner's pictures for the first turn (inbox/ paths of the task's folder)."""


class CodexDriver:
    """The ``codex`` CLI (ChatGPT sign-in) does the whole task in its own container."""

    def drives(self, target: ModelTarget) -> bool:
        return target.provider_kind == "codex"

    async def run(
        self,
        runtime: NativeRuntime,
        ctx: RunContext,
        setup: RunSetup,
        system: str,
        prompt: str,
        pictures: Sequence[str] = (),
    ) -> str:
        from app.runtimes.codex_run import run_with_codex

        return await run_with_codex(runtime, ctx, setup, system, prompt, pictures)


class ClaudeCodeDriver:
    """The ``claude`` CLI (Claude subscription sign-in) does the whole task in its container."""

    def drives(self, target: ModelTarget) -> bool:
        return target.provider_kind == "claude_code"

    async def run(
        self,
        runtime: NativeRuntime,
        ctx: RunContext,
        setup: RunSetup,
        system: str,
        prompt: str,
        pictures: Sequence[str] = (),
    ) -> str:
        from app.runtimes.claude_code_run import run_with_claude_code

        return await run_with_claude_code(runtime, ctx, setup, system, prompt, pictures)


DRIVERS: tuple[TurnDriver, ...] = (CodexDriver(), ClaudeCodeDriver())


def driver_for(target: ModelTarget) -> TurnDriver | None:
    return next((d for d in DRIVERS if d.drives(target)), None)
