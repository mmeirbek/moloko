"""Skills (Sprint 17): reusable how-tos in the agentskills.io ``SKILL.md`` shape —
YAML-ish front matter with ``name`` and ``description``, then the instructions. Agents see the
list (names + descriptions) through ``skill_list`` and read one with ``skill_read``."""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.ide import Skill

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


# --- built-in skills ------------------------------------------------------------------------

BUILTIN_DIR = Path(__file__).with_name("builtin_skills")


@dataclass(frozen=True)
class BuiltinSkill:
    name: str
    description: str
    body: str
    ref: str  # "moloko:<hash>": a new text in a new release updates the owner's copy


@lru_cache(maxsize=1)
def builtin_skills() -> tuple[BuiltinSkill, ...]:
    """The SKILL.md files shipped with moloko (``builtin_skills/``), by name."""
    out = []
    for path in sorted(BUILTIN_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        name, description, body = parse_skill_md(text)
        digest = hashlib.sha256(text.encode()).hexdigest()[:16]
        out.append(BuiltinSkill(name, description, body, f"moloko:{digest}"))
    return tuple(out)


async def ensure_builtin_skills(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Put moloko's built-in skills in the owner's list, so the settings page, the agents'
    tools and the IDE see them like any other. A built-in row follows new releases until the
    owner edits its text (then it is ``manual`` and stays theirs); switching one off is kept.
    Commits only when something changed."""
    rows = {
        s.name: s
        for s in (await db.execute(select(Skill).where(Skill.user_id == user_id))).scalars()
    }
    changed = False
    for skill in builtin_skills():
        row = rows.get(skill.name)
        if row is None:
            db.add(
                Skill(
                    user_id=user_id,
                    name=skill.name,
                    description=skill.description,
                    body=skill.body,
                    source="builtin",
                    source_ref=skill.ref,
                )
            )
            changed = True
        elif row.source == "builtin" and row.source_ref != skill.ref:
            row.description, row.body, row.source_ref = skill.description, skill.body, skill.ref
            changed = True
    if changed:
        try:
            await db.commit()
        except IntegrityError:  # another request added them at the same moment
            await db.rollback()


async def skill_guides(db: AsyncSession, user_id: uuid.UUID, names: tuple[str, ...]) -> str:
    """The owner's enabled skills by name, as one text for a prompt's instructions (a skill is
    the owner's own or a shipped how-to, never outside content)."""
    await ensure_builtin_skills(db, user_id)
    rows = (
        await db.execute(
            select(Skill.name, Skill.body).where(
                Skill.user_id == user_id, Skill.name.in_(names), Skill.enabled.is_(True)
            )
        )
    ).all()
    by_name = dict(rows)
    return "\n\n".join(f"## Skill: {n}\n{by_name[n]}" for n in names if n in by_name)


SKILLS_FOLDER = ".moloko/skills"


def write_skill_files(root: Path, skills: list[tuple[str, str, str]]) -> str:
    """Agent CLIs (Codex, Claude Code) cannot call moloko's ``skill_read``: the owner's enabled
    skills are written into the task's workspace as files and listed in the prompt; the CLI
    reads the one it needs. Kept out of git like the inbox. Returns the prompt section."""
    folder = root / SKILLS_FOLDER
    if not skills:
        for old in folder.glob("*.md"):
            old.unlink()
        return ""
    folder.mkdir(parents=True, exist_ok=True)
    keep = set()
    lines = []
    for name, description, body in skills:
        file = folder / f"{name}.md"
        text = f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n"
        if not file.exists() or file.read_text(encoding="utf-8") != text:
            file.write_text(text, encoding="utf-8")
        keep.add(file.name)
        lines.append(f"- {SKILLS_FOLDER}/{name}.md — {description}")
    for old in folder.glob("*.md"):
        if old.name not in keep:
            old.unlink()  # switched off or deleted since the last run
    exclude = root / ".git" / "info" / "exclude"
    if exclude.parent.is_dir():
        existing = exclude.read_text().splitlines() if exclude.exists() else []
        if "/.moloko/" not in existing:
            exclude.write_text("\n".join([*existing, "/.moloko/"]) + "\n")
    return (
        "The owner's skills (how-tos for recurring work) are files in this folder. Before "
        "work of that kind, read the matching file and follow it:\n" + "\n".join(lines)
    )


async def enabled_skills(db: AsyncSession, user_id: uuid.UUID) -> list[tuple[str, str, str]]:
    await ensure_builtin_skills(db, user_id)
    rows = await db.execute(
        select(Skill.name, Skill.description, Skill.body)
        .where(Skill.user_id == user_id, Skill.enabled.is_(True))
        .order_by(Skill.name)
    )
    return [(n, d, b) for n, d, b in rows.all()]
