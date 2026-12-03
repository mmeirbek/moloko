"""Tier S systems: something that lives through a case's sessions and is then asked the
question. ``moloko`` replays them through moloko's own pipeline; ``letta`` will replay them
into a pinned legacy Letta server (PR 9). Both use the same model and the same judge."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from evals.memory.cases import Case


@dataclass(frozen=True)
class Answer:
    text: str
    memory_chars: int  # memory text in the prompt (owner block + recall)
    tokens: int


class System(Protocol):
    name: str

    async def prepare(self, case: Case) -> object:
        """Live through the sessions; returns whatever ``ask`` needs."""
        ...

    async def ask(self, prepared: object, case: Case) -> Answer: ...

    async def forget(self, prepared: object) -> None:
        """Remove what ``prepare`` created."""
        ...

    async def close(self) -> None: ...
