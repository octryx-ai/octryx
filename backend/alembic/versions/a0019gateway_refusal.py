"""A chat session keeps the gateway's last refusal in its own column, so the note and the device turn's metadata
writes never overwrite each other."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0019gateway_refusal"
down_revision: str | None = "a0018message_author"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("sessions") as batch:
        batch.add_column(sa.Column("gateway_refusal", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("sessions") as batch:
        batch.drop_column("gateway_refusal")
