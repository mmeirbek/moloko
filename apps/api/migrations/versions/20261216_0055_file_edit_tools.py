"""Agents that could write files can now edit them; agents that could read files can search.

fs_edit joins fs_write, fs_grep and fs_glob join fs_read: in every agent's and saved
template's tool list, with the owner's per-tool rule (approve / deny) of the older tool, so a
tool the owner blocked does not come back under a new name. An agent the owner allowed to
write files without asking ("don't ask again" for fs_write) may edit them without asking too.

Revision ID: 0055_file_edit_tools
Revises: 0054_message_generator
Create Date: 2026-12-16 12:00:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0055_file_edit_tools"
down_revision: str | Sequence[str] | None = "0054_message_generator"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The SQL below is built from these constants only (hence the S608 exemptions).
NEW_FROM = {"fs_edit": "fs_write", "fs_grep": "fs_read", "fs_glob": "fs_read"}


def upgrade() -> None:
    for table in ("agents", "agent_templates"):
        for new, old in NEW_FROM.items():
            op.execute(
                f"UPDATE {table} SET allowed_tools = allowed_tools || '[\"{new}\"]'::jsonb "  # noqa: S608
                f"WHERE allowed_tools @> '[\"{old}\"]'::jsonb "
                f"AND NOT allowed_tools @> '[\"{new}\"]'::jsonb"
            )
            op.execute(
                f"UPDATE {table} SET permissions = jsonb_set(permissions, "  # noqa: S608
                f"'{{tools,{new}}}', permissions->'tools'->'{old}') "
                f"WHERE jsonb_typeof(permissions->'tools') = 'object' "
                f"AND permissions->'tools'->>'{old}' IN ('approve', 'deny') "
                f"AND permissions->'tools'->'{new}' IS NULL"
            )
    op.execute(
        "UPDATE agents SET permissions = jsonb_set(permissions, '{always}', "
        "(permissions->'always') || (SELECT jsonb_agg(r || jsonb_build_object("
        "'tool', 'fs_edit', 'id', gen_random_uuid()::text)) "
        "FROM jsonb_array_elements(permissions->'always') r WHERE r->>'tool' = 'fs_write')) "
        "WHERE jsonb_typeof(permissions->'always') = 'array' "
        "AND permissions->'always' @> '[{\"tool\": \"fs_write\"}]'::jsonb "
        "AND NOT permissions->'always' @> '[{\"tool\": \"fs_edit\"}]'::jsonb"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE agents SET permissions = jsonb_set(permissions, '{always}', COALESCE(("
        "SELECT jsonb_agg(r) FROM jsonb_array_elements(permissions->'always') r "
        "WHERE r->>'tool' <> 'fs_edit'), '[]'::jsonb)) "
        "WHERE jsonb_typeof(permissions->'always') = 'array'"
    )
    for table in ("agents", "agent_templates"):
        for new in NEW_FROM:
            op.execute(f"UPDATE {table} SET allowed_tools = allowed_tools - '{new}'")  # noqa: S608
            op.execute(
                f"UPDATE {table} SET permissions = permissions #- '{{tools,{new}}}' "  # noqa: S608
                f"WHERE jsonb_typeof(permissions->'tools') = 'object'"
            )
