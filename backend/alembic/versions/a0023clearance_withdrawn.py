"""A catalog model remembers that an admin set it "not cleared", so no automatic clearance undoes that choice."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0023clearance_withdrawn"
down_revision: str | None = "a0022flow_post_targets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("llm_models") as batch:
        batch.add_column(sa.Column("clearance_withdrawn", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("llm_models") as batch:
        batch.drop_column("clearance_withdrawn")
