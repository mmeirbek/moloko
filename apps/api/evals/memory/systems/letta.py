"""Letta as a Tier S baseline — the interface only; the body ships in PR 9.

Plan (design §1.3, §9): a pinned legacy ``letta/letta`` image (the V1 server, archived on
2026-08-14), one agent per case created over REST with the same OpenAI-compatible model as
moloko, each session's owner messages sent with ``POST /v1/agents/{id}/messages`` in order,
then the question; the same judge grades both systems. The session clock cannot be injected
into Letta, so temporal cases compare with that caveat."""

from __future__ import annotations

from evals.memory.cases import Case
from evals.memory.systems import Answer

NOT_YET = "The Letta baseline is not built yet (memory v3, PR 9). Use --system moloko."


class LettaSessions:
    name = "letta"

    async def prepare(self, case: Case) -> object:
        raise SystemExit(NOT_YET)

    async def ask(self, prepared: object, case: Case) -> Answer:
        raise SystemExit(NOT_YET)

    async def forget(self, prepared: object) -> None:
        return None

    async def close(self) -> None:
        return None
