"""Tier P: build the chat prompt for a case's memory state with moloko's own code (the same
calls as ``chat_prompt()``), so the eval always tests the current text. Never copy prompt
text here.

A case's episodes are free text with the date inside ("28.11.2026 выложил ролик…"), so they
are still rendered as facts: episode rows would need a structured date the cases don't have
(Tier S forms real episodes through reflection). A case's preferences are active help rules,
rendered into the ``help_style`` block by ``memory.help.render_rules`` for the question's
scopes, as a chat answer does."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.memory import prompt
from app.memory.context import render_owner_context
from app.memory.help import chat_scopes, render_rules
from app.memory.profile import render_profile
from app.models.help import HelpPreference
from app.models.memory import Memory
from app.models.persona import Persona
from app.models.profile import ProfileBlock
from app.personas.builtin import BUILTIN_PERSONAS
from app.personas.service import persona_instruction
from evals.memory.cases import Case

MAX_CONTEXT_CHARS = 8000  # MEMORY_CONTEXT_MAX_CHARS default
PROFILE_BLOCK_MAX_CHARS = 1200  # PROFILE_BLOCK_MAX_CHARS default


@dataclass(frozen=True)
class Built:
    system: str | None
    messages: list[dict[str, Any]]
    memory_chars: int  # the owner block: profile, facts (what memory adds to the prompt)


def _personas() -> list[Persona]:
    return [
        Persona(id=uuid.uuid4(), key=b.key, name=b.name, instructions=b.instructions)
        for b in BUILTIN_PERSONAS
    ]


def build(case: Case) -> Built:
    personas = _personas()
    persona = next((p for p in personas if p.key == case.persona), None)
    blocks = dict(case.profile)
    if case.prefs:
        now = datetime.fromisoformat(case.now)
        rules = [
            HelpPreference(text=text, scope="all", status="active", evidence=1, updated_at=now)
            for text in case.prefs
        ]
        scopes = chat_scopes(case.persona, case.question)
        blocks["help_style"] = render_rules(rules, PROFILE_BLOCK_MAX_CHARS, scopes)[0]
    profile = render_profile({k: ProfileBlock(key=k, content=v) for k, v in blocks.items()})
    facts = [
        Memory(memory_type="user", title=f[:60], content=f, project=None, pinned=False)
        for f in (*case.facts, *case.episodes)
    ]
    owner = render_owner_context(profile, facts, MAX_CONTEXT_CHARS).text
    system, context = prompt.compose(
        prompt.ChatPrompt(
            instructions=persona_instruction(persona, personas),
            now=datetime.fromisoformat(case.now),
            owner=owner,
        )
    )
    question = prompt.with_context(context, case.question)
    return Built(system, [{"role": "user", "content": question}], len(owner))
