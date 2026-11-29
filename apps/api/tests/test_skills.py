"""Sprint 17: skills in the SKILL.md format — parsing, import, edit, and the agents' tools."""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from app.ide.skills import SkillInvalid, parse_skill_md
from app.models import User
from tests.conftest import csrf_headers, logged_in_client


def test_parse_skill_md() -> None:
    md = "---\nname: Release Checklist\ndescription: How to cut a release\n---\n\n# Steps\n1. Tag\n"
    assert parse_skill_md(md) == ("release-checklist", "How to cut a release", "# Steps\n1. Tag")
    name, description, _ = parse_skill_md(
        "# Fix flaky tests\n\nWhen CI is red at random.\n\n1. Re-run"
    )
    assert (name, description) == ("fix-flaky-tests", "When CI is red at random.")
    with pytest.raises(SkillInvalid):
        parse_skill_md("---\nname: x\n---\n")


async def test_skills_import_edit_and_agent_tools(app: FastAPI, owner: User) -> None:
    from app.tools.builtin.memory import SkillList, SkillRead

    async with logged_in_client(app) as client:
        resp = await client.post(
            "/api/v1/skills",
            json={
                "markdown": "---\nname: deploy\ndescription: Ship to the server\n---\nRun deploy.sh"
            },
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 201, resp.text
        skill = resp.json()
        assert (skill["name"], skill["source"], skill["enabled"]) == ("deploy", "manual", True)
        # Importing the same name again updates it.
        resp = await client.post(
            "/api/v1/skills",
            json={
                "markdown": "---\nname: deploy\ndescription: Ship it\n---\nRun install.sh",
                "source_ref": "https://x",
            },
            headers=await csrf_headers(client),
        )
        assert resp.json()["id"] == skill["id"] and resp.json()["source"] == "import"
        assert len((await client.get("/api/v1/skills")).json()) == 1

    class Ctx:
        user_id = owner.id
        sessionmaker = app.state.db.sessionmaker

    listed = await SkillList().run(Ctx(), {})  # type: ignore[arg-type]
    assert listed.text == "- deploy: Ship it"
    read = await SkillRead().run(Ctx(), {"name": "deploy"})  # type: ignore[arg-type]
    assert "Run install.sh" in read.text
    missing = await SkillRead().run(Ctx(), {"name": "nope"})  # type: ignore[arg-type]
    assert missing.is_error

    async with logged_in_client(app) as client:
        resp = await client.patch(
            f"/api/v1/skills/{skill['id']}",
            json={"enabled": False},
            headers=await csrf_headers(client),
        )
        assert resp.json()["enabled"] is False
        task = await client.post(
            f"/api/v1/skills/draft-from-task/{owner.id}", headers=await csrf_headers(client)
        )
        assert task.status_code == 404
    assert (await SkillList().run(Ctx(), {})).text == "No skills saved yet."  # type: ignore[arg-type]
