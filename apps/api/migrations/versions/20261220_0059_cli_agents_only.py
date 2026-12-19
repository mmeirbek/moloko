"""Only Claude Code and Codex (owner's decision, 2026-12-20): no own agents, templates,
budgets per agent, agents talking to each other or Orchestrator.

* Every owner gets the two agents (``runtime`` claude_code / codex, full access: an agent CLI
  only works with it). Each takes the model and the standing approvals of the owner's most
  recently changed agent that worked with that CLI, if there is one.
* Every other agent (the Orchestrator, the owner's own agents) is archived, not deleted: old
  tasks, runs, turns and tool calls keep their agent and stay readable. Their unfinished
  tasks are cancelled by the worker at start-up (``workers/recovery.py``), through the
  engine, never here.
* Schedules go to Claude Code — or Codex when their agent worked with Codex.
* The agent↔agent messages and own templates are deleted, with the search index of the
  messages; the columns only those features used are dropped.

Revision ID: 0059_cli_agents_only
Revises: 0058_drop_voice
Create Date: 2026-12-20 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0059_cli_agents_only"
down_revision: str | Sequence[str] | None = "0058_drop_voice"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CLI = {"claude_code": "Claude Code", "codex": "Codex"}

# The owner's latest agent (not archived) that worked with this CLI's model.
_SOURCE = """
    SELECT a.model_config_id, a.permissions
    FROM agents a
    JOIN model_configs m ON m.id = a.model_config_id
    JOIN model_providers p ON p.id = m.provider_id
    WHERE a.user_id = u.id AND a.archived_at IS NULL AND p.kind = CAST(:kind AS varchar)
      AND a.agent_type = 'autonomous'
    ORDER BY a.updated_at DESC
    LIMIT 1
"""


def upgrade() -> None:
    for runtime, name in CLI.items():
        op.get_bind().execute(
            sa.text(
                f"""
                INSERT INTO agents (id, user_id, name, agent_type, runtime, status,
                                    model_config_id, permissions, full_access_since)
                SELECT gen_random_uuid(), u.id, CAST(:name AS varchar), 'autonomous',
                       CAST(:kind AS varchar), 'idle',
                       (SELECT model_config_id FROM ({_SOURCE}) s),
                       COALESCE((SELECT permissions FROM ({_SOURCE}) s), '{{}}'::jsonb),
                       now()
                FROM users u
                WHERE NOT EXISTS (
                    SELECT 1 FROM agents x
                    WHERE x.user_id = u.id AND x.archived_at IS NULL
                      AND x.runtime = CAST(:kind AS varchar)
                )
                """  # noqa: S608 - _SOURCE is a constant in this file
            ),
            {"name": name, "kind": runtime},
        )
    op.execute(
        "UPDATE agents SET archived_at = now() "
        "WHERE archived_at IS NULL AND runtime NOT IN ('claude_code', 'codex')"
    )
    op.create_index(
        "uq_agents_cli",
        "agents",
        ["user_id", "runtime"],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL AND runtime IN ('claude_code', 'codex')"),
    )

    # Schedules: the agent of the same CLI, else Claude Code.
    op.execute(
        """
        UPDATE schedules s SET agent_id = (
            SELECT n.id FROM agents n
            WHERE n.user_id = s.user_id AND n.archived_at IS NULL
              AND n.runtime = COALESCE((
                  SELECT p.kind FROM agents o
                  JOIN model_configs m ON m.id = o.model_config_id
                  JOIN model_providers p ON p.id = m.provider_id
                  WHERE o.id = s.agent_id AND p.kind IN ('claude_code', 'codex')
              ), 'claude_code')
        )
        WHERE s.agent_id IS NULL
           OR s.agent_id NOT IN (
               SELECT id FROM agents WHERE runtime IN ('claude_code', 'codex')
                 AND archived_at IS NULL
           )
        """
    )
    op.drop_column("schedules", "target")

    op.execute("DELETE FROM search_chunks WHERE source_type = 'agent_message'")
    op.execute(
        "DELETE FROM system_settings WHERE key = 'coding' OR key LIKE 'agent_budget_alerts:%'"
    )
    op.drop_table("agent_messages")
    op.drop_table("agent_templates")
    for column in ("contacts", "animal", "template_key", "template_version", "monthly_budget_usd"):
        op.drop_column("agents", column)
    op.drop_column("users", "full_access_all_since")


def downgrade() -> None:
    # The agents stay as they are (archived ones are not brought back); the dropped data is
    # gone, the columns and tables come back empty.
    op.add_column(
        "users", sa.Column("full_access_all_since", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("agents", sa.Column("monthly_budget_usd", sa.Numeric(12, 2), nullable=True))
    op.add_column("agents", sa.Column("template_version", sa.String(16), nullable=True))
    op.add_column("agents", sa.Column("template_key", sa.String(64), nullable=True))
    op.add_column("agents", sa.Column("animal", sa.String(40), nullable=True))
    op.add_column(
        "agents",
        sa.Column(
            "contacts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "schedules",
        sa.Column("target", sa.String(16), server_default="agent", nullable=False),
    )
    op.alter_column("schedules", "target", server_default=None)
    op.drop_index("uq_agents_cli", table_name="agents")
    jsonb = postgresql.JSONB(astext_type=sa.Text())
    now = sa.text("now()")
    op.create_table(
        "agent_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("specialization", sa.String(64), nullable=True),
        sa.Column("model_config_id", sa.Uuid(), nullable=True),
        sa.Column("system_prompt", sa.Text(), server_default="", nullable=False),
        sa.Column("autonomy_level", sa.String(16), server_default="supervised", nullable=False),
        sa.Column("allowed_tools", jsonb, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("permissions", jsonb, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("limits", jsonb, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("memory_settings", jsonb, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("monthly_budget_usd", sa.Numeric(12, 2), nullable=True),
        sa.Column("source_agent_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_agent_templates"),
        sa.UniqueConstraint("user_id", "name", name="uq_agent_templates_user_id"),
        sa.ForeignKeyConstraint(
            ["model_config_id"],
            ["model_configs.id"],
            name="fk_agent_templates_model_config_id_model_configs",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_agent_id"],
            ["agents.id"],
            name="fk_agent_templates_source_agent_id_agents",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_agent_templates_user_id_users", ondelete="CASCADE"
        ),
    )
    op.create_table(
        "agent_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("sender_agent_id", sa.Uuid(), nullable=False),
        sa.Column("receiver_agent_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=True),
        sa.Column("message_type", sa.String(32), nullable=False),
        sa.Column("content", jsonb, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error", sa.String(300), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_agent_messages"),
        sa.ForeignKeyConstraint(
            ["receiver_agent_id"],
            ["agents.id"],
            name="fk_agent_messages_receiver_agent_id_agents",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["sender_agent_id"],
            ["agents.id"],
            name="fk_agent_messages_sender_agent_id_agents",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_agent_messages_user_id_users", ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_agent_messages_receiver", "agent_messages", ["receiver_agent_id", "created_at"]
    )
    op.create_index("ix_agent_messages_run_id", "agent_messages", ["run_id"])
    op.create_index("ix_agent_messages_sender", "agent_messages", ["sender_agent_id", "created_at"])
