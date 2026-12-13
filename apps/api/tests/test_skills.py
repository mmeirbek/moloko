"""Sprint 17: skills in the SKILL.md format — parsing, import, edit, and the agents' tools."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy import update

from app.core.redis import create_redis
from app.events import bus
from app.ide.skills import SkillInvalid, parse_skill_md
from app.models import Task, User
from tests.conftest import (
    TEST_REDIS_URL,
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    logged_in_client,
    run_agent,
)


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
        names = [s["name"] for s in (await client.get("/api/v1/skills")).json()]
        assert names.count("deploy") == 1

    class Ctx:
        user_id = owner.id
        sessionmaker = app.state.db.sessionmaker

    listed = await SkillList().run(Ctx(), {})  # type: ignore[arg-type]
    assert "- deploy: Ship it" in listed.text.splitlines()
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
    assert "deploy" not in (await SkillList().run(Ctx(), {})).text  # type: ignore[arg-type]


async def test_built_in_skills_follow_releases_until_the_owner_edits_them(
    app: FastAPI, owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.ide import skills as catalog

    shipped = {s.name for s in catalog.builtin_skills()}
    assert {"video-workflow", "video-hooks", "video-platform-rules"} <= shipped
    async with logged_in_client(app) as client:
        listed = {s["name"]: s for s in (await client.get("/api/v1/skills")).json()}
        assert shipped <= set(listed) and listed["video-hooks"]["source"] == "builtin"
        hooks, rules = listed["video-hooks"], listed["video-platform-rules"]
        headers = await csrf_headers(client)
        # The owner edits one (it becomes theirs) and switches another off.
        resp = await client.patch(
            f"/api/v1/skills/{hooks['id']}", json={"body": "Мой хук."}, headers=headers
        )
        assert resp.json()["source"] == "manual"
        await client.patch(
            f"/api/v1/skills/{rules['id']}", json={"enabled": False}, headers=headers
        )
        # A built-in one cannot be deleted (it would come back): switch it off instead.
        resp = await client.delete(f"/api/v1/skills/{rules['id']}", headers=headers)
        assert resp.status_code == 409 and resp.json()["error"]["code"] == "skill_builtin"

    # A new release changes every shipped text.
    new = tuple(
        catalog.BuiltinSkill(s.name, s.description, s.body + "\nv2", s.ref + "x")
        for s in catalog.builtin_skills()
    )
    monkeypatch.setattr(catalog, "builtin_skills", lambda: new)
    async with logged_in_client(app) as client:
        listed = {s["name"]: s for s in (await client.get("/api/v1/skills")).json()}
    assert listed["video-hooks"]["body"] == "Мой хук."  # the owner's edit stays
    assert listed["video-platform-rules"]["body"].endswith("v2")  # updated…
    assert listed["video-platform-rules"]["enabled"] is False  # …and still off
    assert len([n for n in listed if n == "video-hooks"]) == 1


def test_skill_files_for_agent_clis(tmp_path: Path) -> None:
    from app.ide.skills import write_skill_files

    (tmp_path / ".git" / "info").mkdir(parents=True)
    (tmp_path / ".moloko" / "skills").mkdir(parents=True)
    (tmp_path / ".moloko" / "skills" / "old.md").write_text("switched off since")
    section = write_skill_files(tmp_path, [("video-hooks", "Хуки", "Первые 3 секунды.")])
    files = sorted(p.name for p in (tmp_path / ".moloko" / "skills").iterdir())
    assert files == ["video-hooks.md"]
    assert "Первые 3 секунды." in (tmp_path / ".moloko/skills/video-hooks.md").read_text()
    assert ".moloko/skills/video-hooks.md — Хуки" in section
    assert "/.moloko/" in (tmp_path / ".git/info/exclude").read_text().splitlines()
    assert write_skill_files(tmp_path, []) == ""
    assert not list((tmp_path / ".moloko" / "skills").iterdir())


async def test_a_budget_alert_of_a_skill_draft_reaches_the_clients_live(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    """The draft's model call crosses the monthly limit: its ``budget.warning`` is stored
    and published to the open clients (it was committed without being published)."""
    async with logged_in_client(app) as client:
        model = await add_mock_model(client)
        await client.patch(
            f"/api/v1/models/{model['id']}",
            json={"input_price_per_mtok": "1000", "output_price_per_mtok": "20"},
            headers=await csrf_headers(client),
        )
        agent = await create_agent(client)
        task_id = (await run_agent(client, agent["id"], "Release", "Cut it")).json()["task"]["id"]
        async with app.state.db.sessionmaker() as db:  # a finished task, nothing spent yet
            await db.execute(
                update(Task)
                .where(Task.id == uuid.UUID(task_id))
                .values(status="completed", result="Tagged and shipped.")
            )
            await db.commit()
        resp = await client.put(
            "/api/v1/costs/budget",
            json={"monthly_limit_usd": "0.01", "warn_percent": 99, "hard_stop": False},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        redis = create_redis(TEST_REDIS_URL, socket_timeout=None)
        pubsub = redis.pubsub()
        await pubsub.subscribe(bus.channel(owner.id))
        await pubsub.get_message(timeout=1)  # subscribe confirmation
        resp = await client.post(
            f"/api/v1/skills/draft-from-task/{task_id}", headers=await csrf_headers(client)
        )
        assert resp.status_code == 200, resp.text
    published = []
    while message := await pubsub.get_message(ignore_subscribe_messages=True, timeout=2):
        published.append(json.loads(message["data"])["type"])
    await pubsub.aclose()  # type: ignore[no-untyped-call]
    await redis.aclose()
    assert "budget.warning" in published
