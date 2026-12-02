"""Builds the chat prompt for a case with moloko's own code, so the eval always tests the
current text. Update this adapter when the chat's prompt assembly changes; never copy prompt
text here."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.memory import prompt
from app.memory.context import render_owner_context
from app.memory.profile import render_profile
from app.models.memory import Memory
from app.models.persona import Persona
from app.models.profile import ProfileBlock
from app.personas.builtin import BUILTIN_PERSONAS
from app.personas.service import persona_instruction
from app.services import chat_memory
from evals.companion.cases import Case

MAX_CONTEXT_CHARS = 8000  # MEMORY_CONTEXT_MAX_CHARS default


def _personas() -> list[Persona]:
    return [
        Persona(id=uuid.uuid4(), key=b.key, name=b.name, instructions=b.instructions)
        for b in BUILTIN_PERSONAS
    ]


def build(case: Case) -> tuple[str | None, list[dict[str, Any]]]:
    personas = _personas()
    persona = next((p for p in personas if p.key == case.persona), None)
    profile = render_profile({k: ProfileBlock(key=k, content=v) for k, v in case.profile.items()})
    facts = [
        Memory(memory_type="user", title=f[:60], content=f, project=None, pinned=False)
        for f in case.facts
    ]
    due = [(line.split(":", 1)[0], line) for line in case.learning if line.startswith("Card")]
    topics = [line for line in case.learning if not line.startswith("Card")] or (
        ["(see due cards)"] if due else []
    )
    system = prompt.compose(
        prompt.ChatPrompt(
            instructions=persona_instruction(persona, personas),
            now=datetime.fromisoformat(case.now),
            owner=render_owner_context(profile, facts, MAX_CONTEXT_CHARS),
            learning=prompt.render_learning(topics, due),
            summary=chat_memory.summary_block(case.summary) if case.summary else "",
        )
    )
    messages = [{"role": r, "content": t} for r, t in case.history]
    messages.append({"role": "user", "content": case.message})
    return system, messages
