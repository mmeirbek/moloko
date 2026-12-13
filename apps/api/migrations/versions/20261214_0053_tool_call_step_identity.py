"""A tool call is identified by its run, step and the model's call id.

OpenAI-compatible servers reuse call ids from step to step (or send none, and the adapter
numbers them ``call_0``…); with the old ``(run_id, call_id)`` key a later call found an
earlier call's row and got its old result without running.

Revision ID: 0053_tool_call_step_identity
Revises: 0052_search_words_index
Create Date: 2026-12-14 12:00:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0053_tool_call_step_identity"
down_revision: str | Sequence[str] | None = "0052_search_words_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_tool_calls_run_id", "tool_calls", type_="unique")
    op.create_unique_constraint("uq_tool_calls_run_id", "tool_calls", ["run_id", "step", "call_id"])


def downgrade() -> None:
    op.drop_constraint("uq_tool_calls_run_id", "tool_calls", type_="unique")
    op.create_unique_constraint("uq_tool_calls_run_id", "tool_calls", ["run_id", "call_id"])
