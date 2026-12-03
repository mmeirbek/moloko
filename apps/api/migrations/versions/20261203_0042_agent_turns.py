"""Sprint 22: turns of an agent run (the run is the thread), built from the stored history.

Revision ID: 0042_agent_turns
Revises: 0040_memory_mention
Create Date: 2026-12-03 23:00:00+00:00

0041 is taken by the video studio (PR #95); whichever merges second re-chains onto the other.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0042_agent_turns"
down_revision: str | Sequence[str] | None = "0040_memory_mention"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_LIST = sa.text("'[]'::jsonb")


def upgrade() -> None:
    op.create_table(
        "agent_turns",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("step", sa.Integer(), nullable=True),
        sa.Column("input", postgresql.JSONB(), server_default=JSON_LIST, nullable=False),
        sa.Column("output", sa.Text(), server_default="", nullable=False),
        sa.Column("tool_calls", postgresql.JSONB(), server_default=JSON_LIST, nullable=False),
        sa.Column("items", postgresql.JSONB(), server_default=JSON_LIST, nullable=False),
        sa.Column("model", sa.String(length=200), nullable=True),
        sa.Column(
            "usage", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("cost_usd", sa.Numeric(precision=12, scale=6), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.id"],
            name=op.f("fk_agent_turns_run_id_agent_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_agent_turns_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_turns")),
        sa.UniqueConstraint("run_id", "ordinal", name=op.f("uq_agent_turns_run_id")),
    )
    op.create_index("ix_agent_turns_task", "agent_turns", ["task_id", "ordinal"], unique=False)

    # History: runs of moloko's own loop → one model turn per stored agent.message event
    # (its payload has the step, the text, the tool calls and the tokens).
    op.execute(
        """
        INSERT INTO agent_turns (id, user_id, run_id, task_id, ordinal, kind, status, step,
                                 output, tool_calls, usage, started_at, finished_at)
        SELECT gen_random_uuid(), e.user_id, e.run_id, r.task_id,
               row_number() OVER (PARTITION BY e.run_id ORDER BY e.seq), 'model', 'completed',
               CASE WHEN jsonb_typeof(e.payload->'step') = 'number'
                    THEN (e.payload->>'step')::int END,
               coalesce(e.payload->>'text', ''),
               CASE WHEN jsonb_typeof(e.payload->'tool_calls') = 'array'
                    THEN e.payload->'tool_calls' ELSE '[]'::jsonb END,
               CASE WHEN jsonb_typeof(e.payload->'usage') = 'object'
                    THEN e.payload->'usage' ELSE '{}'::jsonb END,
               e.created_at, e.created_at
        FROM agent_events e JOIN agent_runs r ON r.id = e.run_id
        WHERE e.type = 'agent.message'
          AND NOT EXISTS (SELECT 1 FROM agent_events c
                          WHERE c.run_id = e.run_id AND c.type = 'agent.codex_step')
        """
    )
    # Runs of Codex / Claude Code → one CLI turn each, its steps as items, its last message
    # as the output.
    op.execute(
        """
        INSERT INTO agent_turns (id, user_id, run_id, task_id, ordinal, kind, status, step,
                                 output, items, started_at, finished_at)
        SELECT gen_random_uuid(), min(e.user_id::text)::uuid, e.run_id, min(r.task_id::text)::uuid,
               1, 'cli', 'completed', max(r.steps),
               coalesce((array_agg(e.payload->>'text' ORDER BY e.seq DESC)
                         FILTER (WHERE e.type = 'agent.message'))[1], ''),
               coalesce(jsonb_agg(e.payload ORDER BY e.seq)
                        FILTER (WHERE e.type = 'agent.codex_step'), '[]'::jsonb),
               min(e.created_at), max(e.created_at)
        FROM agent_events e JOIN agent_runs r ON r.id = e.run_id
        WHERE e.type IN ('agent.message', 'agent.codex_step')
          AND EXISTS (SELECT 1 FROM agent_events c
                      WHERE c.run_id = e.run_id AND c.type = 'agent.codex_step')
        GROUP BY e.run_id
        """
    )


def downgrade() -> None:
    op.drop_index("ix_agent_turns_task", table_name="agent_turns")
    op.drop_table("agent_turns")
