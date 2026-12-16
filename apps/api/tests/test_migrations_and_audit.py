from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app.models import Base
from app.services.audit import AuditService
from tests.conftest import TEST_DATABASE_URL, run_alembic


@pytest.fixture
async def scratch_database_url() -> AsyncIterator[str]:
    """A separate, empty database so up/down migrations don't disturb other tests."""
    url = make_url(TEST_DATABASE_URL)
    name = f"{url.database}_migrations"
    admin = create_async_engine(url, isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield url.set(database=name).render_as_string(hide_password=False)
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.dispose()


def _diff(connection: Connection) -> list[object]:
    ctx = MigrationContext.configure(connection, opts={"compare_type": True})
    return list(compare_metadata(ctx, Base.metadata))


async def test_migrations_up_down_up_and_match_models(scratch_database_url: str) -> None:
    await run_alembic(scratch_database_url, command.upgrade, "head")
    engine = create_async_engine(scratch_database_url)
    try:
        async with engine.connect() as conn:
            assert await conn.run_sync(_diff) == [], "models and migrations disagree"
        await run_alembic(scratch_database_url, command.downgrade, "base")
        async with engine.connect() as conn:
            tables = (
                await conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
            ).scalars()
            assert set(tables) <= {"alembic_version"}
        await run_alembic(scratch_database_url, command.upgrade, "head")
    finally:
        await engine.dispose()


@pytest.mark.parametrize(
    "statement",
    ["UPDATE audit_logs SET action = 'tampered'", "DELETE FROM audit_logs"],
)
async def test_audit_log_is_append_only(app: FastAPI, statement: str) -> None:
    async with app.state.db.sessionmaker() as s:
        await AuditService(s).record("test.event", "success", actor_type="system")
        await s.commit()
    async with app.state.db.sessionmaker() as s:
        with pytest.raises(DBAPIError, match="append-only"):
            await s.execute(text(statement))


async def test_migration_drops_teacher_and_coach_roles(scratch_database_url: str) -> None:
    # 0031: the two roles go; a chat that used one keeps going with no role, and if one of them
    # was the default, the friend becomes the default again.
    await run_alembic(scratch_database_url, command.upgrade, "0030_drop_learning")
    engine = create_async_engine(scratch_database_url)
    try:
        async with engine.begin() as conn:
            user_id = (
                await conn.execute(
                    text(
                        "INSERT INTO users (id, username, password_hash, display_name) "
                        "VALUES (gen_random_uuid(), 'o', 'x', 'O') RETURNING id"
                    )
                )
            ).scalar_one()
            for key, default in (("friend", False), ("teacher", True), ("coach", False)):
                await conn.execute(
                    text(
                        "INSERT INTO personas (id, user_id, key, builtin, name, emoji, summary, "
                        "instructions, is_default) VALUES (gen_random_uuid(), :u, :k, true, "
                        ":k, '', '', 'x', :d)"
                    ).bindparams(u=user_id, k=key, d=default)
                )
            await conn.execute(
                text(
                    "INSERT INTO conversations (id, user_id, title, persona_id) "
                    "SELECT gen_random_uuid(), :u, 'chat', id FROM personas WHERE key = 'teacher'"
                ).bindparams(u=user_id)
            )
        await run_alembic(scratch_database_url, command.upgrade, "head")
        async with engine.connect() as conn:
            rows = (await conn.execute(text("SELECT key, is_default FROM personas"))).all()
            assert sorted(rows) == [("friend", True)]
            chat_persona = (
                await conn.execute(text("SELECT persona_id FROM conversations"))
            ).scalar_one()
            assert chat_persona is None
    finally:
        await engine.dispose()


async def test_migration_builds_turns_from_the_stored_history(scratch_database_url: str) -> None:
    # 0042: runs keep their steps — one model turn per agent.message, one CLI turn per
    # Codex / Claude Code run with its steps as items.
    await run_alembic(scratch_database_url, command.upgrade, "0040_memory_mention")
    engine = create_async_engine(scratch_database_url)
    try:
        async with engine.begin() as conn:

            async def one(sql: str, **params: object) -> object:
                return (await conn.execute(text(sql).bindparams(**params))).scalar_one()

            user = await one(
                "INSERT INTO users (id, username, password_hash, display_name) "
                "VALUES (gen_random_uuid(), 'o', 'x', 'O') RETURNING id"
            )
            agent = await one(
                "INSERT INTO agents (id, user_id, name, agent_type) "
                "VALUES (gen_random_uuid(), :u, 'A', 'autonomous') RETURNING id",
                u=user,
            )
            runs = []
            for steps in (2, 3):
                runs.append(
                    await one(
                        "INSERT INTO agent_runs (id, user_id, agent_id, task_id, status, steps) "
                        "VALUES (gen_random_uuid(), :u, :a, gen_random_uuid(), 'completed', :s) "
                        "RETURNING id",
                        u=user,
                        a=agent,
                        s=steps,
                    )
                )
            native, codex = runs
            events = [
                (
                    native,
                    "agent.message",
                    '{"step": 1, "text": "look", "tool_calls": '
                    '[{"name": "fs_read", "arguments": {}}], "usage": {"input_tokens": 5}}',
                ),
                (native, "agent.message", '{"step": 2, "text": "done"}'),
                (codex, "agent.codex_step", '{"step": 1, "kind": "command", "title": "ls"}'),
                (codex, "agent.codex_step", '{"step": 2, "kind": "files", "title": "a.py"}'),
                (codex, "agent.message", '{"step": 3, "text": "fixed"}'),
            ]
            for run, kind, payload in events:
                await conn.execute(
                    text(
                        "INSERT INTO agent_events (id, type, user_id, run_id, payload) "
                        "VALUES (gen_random_uuid(), :t, :u, :r, CAST(:p AS jsonb))"
                    ).bindparams(t=kind, u=user, r=run, p=payload)
                )
        await run_alembic(scratch_database_url, command.upgrade, "head")
        async with engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT run_id, ordinal, kind, status, step, output, "
                        "jsonb_array_length(tool_calls), jsonb_array_length(items), usage "
                        "FROM agent_turns ORDER BY run_id = :n DESC, ordinal"
                    ).bindparams(n=native)
                )
            ).all()
    finally:
        await engine.dispose()
    assert [tuple(r)[1:] for r in rows] == [
        (1, "model", "completed", 1, "look", 1, 0, {"input_tokens": 5}),
        (2, "model", "completed", 2, "done", 0, 0, {}),
        (1, "cli", "completed", 3, "fixed", 0, 2, {}),
    ]


async def test_migration_remembers_the_template_of_older_agents(scratch_database_url: str) -> None:
    # 0051: an agent made from a built-in template learns its key from its agent.created
    # audit row; an agent made by hand or from an own template stays without one.
    await run_alembic(scratch_database_url, command.upgrade, "0050_render_progress")
    engine = create_async_engine(scratch_database_url)
    try:
        async with engine.begin() as conn:
            user_id = (
                await conn.execute(
                    text(
                        "INSERT INTO users (id, username, password_hash, display_name) "
                        "VALUES (gen_random_uuid(), 'o', 'x', 'O') RETURNING id"
                    )
                )
            ).scalar_one()
            origins = {
                "builtin": '{"template": "researcher", "template_source": "builtin"}',
                "own": '{"template": "11111111-1111-1111-1111-111111111111", '
                '"template_source": "own"}',
                "hand": "{}",
            }
            for name, details in origins.items():
                await conn.execute(
                    text(
                        "WITH a AS (INSERT INTO agents (id, user_id, name, agent_type) "
                        "VALUES (gen_random_uuid(), :u, :n, 'autonomous') RETURNING id) "
                        "INSERT INTO audit_logs (id, actor_type, user_id, action, outcome, "
                        "resource_type, resource_id, details) SELECT gen_random_uuid(), 'user', "
                        ":u, 'agent.created', 'success', 'agent', a.id::text, "
                        "CAST(:d AS jsonb) FROM a"
                    ).bindparams(u=user_id, n=name, d=details)
                )
        await run_alembic(scratch_database_url, command.upgrade, "head")
        async with engine.connect() as conn:
            found = (
                await conn.execute(text("SELECT name, template_key, template_version FROM agents"))
            ).all()
    finally:
        await engine.dispose()
    assert sorted(found) == [
        ("builtin", "researcher", None),
        ("hand", None, None),
        ("own", None, None),
    ]


async def test_migration_gives_file_writers_fs_edit_with_the_owners_rule(
    scratch_database_url: str,
) -> None:
    # 0055: fs_edit joins fs_write, fs_grep/fs_glob join fs_read — with the owner's rule
    # for the older tool, so a blocked tool does not come back under a new name.
    await run_alembic(scratch_database_url, command.upgrade, "0054_message_generator")
    engine = create_async_engine(scratch_database_url)
    agents = {
        "writer": ('["fs_read", "fs_write"]', '{"tools": {"fs_write": "deny"}}'),
        "trusted": (
            '["fs_write"]',
            '{"always": [{"id": "1", "tool": "fs_write", "scope": ""}, '
            '{"id": "2", "tool": "terminal_run", "scope": "pytest"}]}',
        ),
        "reader": ('["fs_read"]', "{}"),
        "web": ('["web_search"]', "{}"),
    }
    try:
        async with engine.begin() as conn:
            user_id = (
                await conn.execute(
                    text(
                        "INSERT INTO users (id, username, password_hash, display_name) "
                        "VALUES (gen_random_uuid(), 'o', 'x', 'O') RETURNING id"
                    )
                )
            ).scalar_one()
            for name, (tools, permissions) in agents.items():
                await conn.execute(
                    text(
                        "INSERT INTO agents (id, user_id, name, agent_type, allowed_tools, "
                        "permissions) VALUES (gen_random_uuid(), :u, :n, 'autonomous', "
                        "CAST(:t AS jsonb), CAST(:p AS jsonb))"
                    ).bindparams(u=user_id, n=name, t=tools, p=permissions)
                )
        await run_alembic(scratch_database_url, command.upgrade, "head")
        async with engine.connect() as conn:
            found = {
                r.name: (r.allowed_tools, r.permissions)
                for r in await conn.execute(
                    text("SELECT name, allowed_tools, permissions FROM agents")
                )
            }
    finally:
        await engine.dispose()
    assert found == {
        "writer": (
            ["fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob"],
            {"tools": {"fs_write": "deny", "fs_edit": "deny"}},
        ),
        "reader": (["fs_read", "fs_grep", "fs_glob"], {}),
        "web": (["web_search"], {}),
        "trusted": (["fs_write", "fs_edit"], found["trusted"][1]),
    }
    always = found["trusted"][1]["always"]
    assert [(r["tool"], r["scope"]) for r in always] == [
        ("fs_write", ""),
        ("terminal_run", "pytest"),
        ("fs_edit", ""),
    ]
    assert always[2]["id"] not in ("1", "2")
