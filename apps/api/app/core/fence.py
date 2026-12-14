"""Untrusted text (memory, files, web, tool and other agents' output) goes into a prompt
inside a fence: ``<tag … trust="untrusted">…</tag>``. Text that looks like ANY of the app's
fence tags is neutralised (``<`` → ``&lt;``), so one source cannot close another source's
fence, or the one around it, and pose as instructions. Every fence tag is listed here."""

from __future__ import annotations

import re
from collections.abc import Iterable

FENCE_TAGS = frozenset(
    {
        # memory and chat context (memory/*, services/chat_memory.py)
        *("memory", "work", "record", "episode", "episodes", "observation"),
        *("known_observations", "known_facts", "known_episodes", "fact", "facts", "group"),
        *("profile", "block", "blocks_to_write", "help_rules", "rule", "assistant_reply"),
        *("owner_message", "conversation_summary", "recalled", "previous_summary"),
        *("new_messages", "previous_answer", "session"),
        # files, tools, the web
        *("attachment", "tool_output", "result", "page", "task"),
        # agents writing to agents (agents/team.py, orchestrator/scheduler.py)
        *("agent_answer", "input", "request", "context"),
        # proactive messages (outreach/engine.py)
        *("waiting", "recent_from_moloko"),
        # chess, planner, project sorting, videos
        *("position_data", "game_data", "plan", "projects", "memory_project_names"),
        *("recent_chats_without_project", "item", "owner", "idea"),
    }
)
_TAG = re.compile(
    r"<(?=/?(?:" + "|".join(sorted(FENCE_TAGS, key=len, reverse=True)) + r")\b)", re.IGNORECASE
)


def neutralise(text: str, tags: Iterable[str] | None = None) -> str:
    """``text`` with every fence tag (or only ``tags``) made harmless."""
    if tags is None:
        return _TAG.sub("&lt;", text)
    names = "|".join(re.escape(t) for t in tags)
    return re.sub(rf"<(?=/?(?:{names})\b)", "&lt;", text, flags=re.IGNORECASE)


def attr(value: str, limit: int = 300) -> str:
    """An attribute value: one line, no quotes, no fence tags."""
    return neutralise(" ".join(value.split())).replace('"', "'")[:limit]


def fence(tag: str, body: str, **attrs: str) -> str:
    """``body`` inside ``<tag … trust="untrusted">``. The tag must be one of ``FENCE_TAGS``."""
    assert tag in FENCE_TAGS, tag
    extra = "".join(f' {k}="{attr(v)}"' for k, v in attrs.items())
    return f'<{tag}{extra} trust="untrusted">\n{neutralise(body)}\n</{tag}>'
