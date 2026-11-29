"""Skills (Sprint 17): reusable how-tos in the agentskills.io ``SKILL.md`` shape —
YAML-ish front matter with ``name`` and ``description``, then the instructions. Agents see the
list (names + descriptions) through ``skill_list`` and read one with ``skill_read``."""

from __future__ import annotations

import re

from app.core.errors import AppError

NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_BODY = 40_000


class SkillInvalid(AppError):
    status_code = 422
    code = "skill_invalid"
    message = "This skill is not valid."


def slug(value: str) -> str:
    out = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return out[:64] or "skill"


def parse_skill_md(text: str) -> tuple[str, str, str]:
    """SKILL.md → (name, description, body). Front matter is optional when the first heading
    gives the name; the description then is the first paragraph."""
    text = text.replace("\r\n", "\n").strip()
    name = description = ""
    body = text
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end > 0:
            for line in text[4:end].splitlines():
                key, _, value = line.partition(":")
                value = value.strip().strip("\"'")
                if key.strip() == "name":
                    name = value
                elif key.strip() == "description":
                    description = value
            body = text[end + 4 :].strip()
    if not name:
        heading = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
        name = heading.group(1) if heading else ""
    if not description:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        description = next((p for p in paragraphs if not p.startswith("#")), "")
    name = slug(name)
    if not body:
        raise SkillInvalid("The skill has no instructions.")
    if len(body) > MAX_BODY:
        raise SkillInvalid(f"The skill is too long (at most {MAX_BODY} characters).")
    return name, " ".join(description.split())[:500] or name, body
