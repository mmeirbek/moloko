"""Teacher mode moved to moloko learn (2026-12-02): drop its tables.

Learning topics, review cards and the review log now live in the separate moloko-learn repository.
Export them before upgrading if you want to keep them (see the pull request):
    pg_dump -t learning_topics -t review_cards -t review_logs --data-only

Revision ID: 0030_drop_learning
Revises: 0029_memory_reflection_cursor
Create Date: 2026-12-02 18:00:00+00:00
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

revision: str = "0030_drop_learning"
down_revision: str | Sequence[str] | None = "0029_memory_reflection_cursor"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _created_them() -> ModuleType:
    """0025_learning, which created the tables: its downgrade drops them, its upgrade restores them."""
    path = Path(__file__).with_name("20261201_0025_learning.py")
    spec = importlib.util.spec_from_file_location("_migration_0025_learning", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def upgrade() -> None:
    _created_them().downgrade()


def downgrade() -> None:
    _created_them().upgrade()
