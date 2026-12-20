"""One background model (owner's decision, 2026-12-20): the eight per-job model choices in
Settings become one «Фоновая модель».

The owner's own choice becomes the memory-learning model when it was set, else the first
one set in the order below; with all of them equal (the usual case) that is simply their
value. The old keys are removed. Downgrade gives every job the one model.

Revision ID: 0060_one_background_model
Revises: 0059_cli_agents_only
Create Date: 2026-12-20 18:00:00+00:00
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060_one_background_model"
down_revision: str | Sequence[str] | None = "0059_cli_agents_only"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = (
    "memory_learn_model",
    "chat_summary_model",
    "memory_sleep_model",
    "projects_model",
    "outreach_model",
    "chess_coach_model",
    "chess_review_model",
    "video_script_model",
)
NEW = "background_model"


def _rows() -> list[tuple[object, dict[str, object]]]:
    rows = op.get_bind().execute(
        sa.text("SELECT id, value FROM system_settings WHERE key = 'owner_settings'")
    )
    return [(r.id, dict(r.value or {})) for r in rows]


def _save(row_id: object, value: dict[str, object]) -> None:
    op.get_bind().execute(
        sa.text("UPDATE system_settings SET value = CAST(:v AS jsonb) WHERE id = :id"),
        {"v": json.dumps(value), "id": row_id},
    )


def upgrade() -> None:
    for row_id, value in _rows():
        chosen = [v.strip() for k in OLD if isinstance(v := value.get(k), str) and v.strip()]
        if not any(k in value for k in OLD):
            continue
        for k in OLD:
            value.pop(k, None)
        if chosen and not value.get(NEW):
            value[NEW] = chosen[0]  # OLD starts with the memory-learning model
        _save(row_id, value)


def downgrade() -> None:
    for row_id, value in _rows():
        if NEW not in value:
            continue
        model = value.pop(NEW)
        if isinstance(model, str) and model.strip():
            value.update(dict.fromkeys(OLD, model))
        _save(row_id, value)
