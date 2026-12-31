"""Align the original delivery function with the provider-neutral catalog wording."""

import sqlalchemy as sa

from alembic import op

revision = "a0037delivery_description"
down_revision = "a0036verification"
branch_labels = None
depends_on = None

_SUFFIX = ", issues, pull requests and branches, through the connections the role is granted."
_ORIGINAL = "Connector writes: Jira, Confluence" + _SUFFIX
_CURRENT = "Connector writes: tickets, pages" + _SUFFIX


def _rename(previous: str, replacement: str) -> None:
    # Only the exact row shipped in the baseline. Never reinterpret an administrator's edits.
    functions = sa.table("work_role_functions", sa.column("description"), sa.column("tools_json"))
    op.execute(functions.update().where(
        sa.text("id = '8bf7f588-b2cb-4038-8e35-a0e15933c2de' AND key = 'delivery' AND name = 'Delivery' "
                "AND project_id IS NULL AND scope_key = 'global' AND built_in IS TRUE "
                "AND version = 1 AND tools_version = 1 AND created_by IS NULL AND updated_by IS NULL"),
        functions.c.description == op.inline_literal(previous),
        sa.cast(functions.c.tools_json, sa.Text) == op.inline_literal('["connector:*:write"]'),
    ).values(description=op.inline_literal(replacement)))


def upgrade() -> None:
    _rename(_ORIGINAL, _CURRENT)


def downgrade() -> None:
    _rename(_CURRENT, _ORIGINAL)
