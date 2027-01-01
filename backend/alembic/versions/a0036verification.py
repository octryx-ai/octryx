"""Bound human reviews to a correction and its verified revision."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0036verification"
down_revision: str | None = "a0035answer_corrections"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "knowledge_verifications"
_REFUSAL = "Downgrade refused: knowledge_verifications holds data"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("case_id", sa.String(36), sa.ForeignKey("knowledge_answer_corrections.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("verified_key", sa.String(128), nullable=False),
        sa.Column("valid_until", sa.Date()),
        sa.Column("retired", sa.Boolean(), nullable=False),
        sa.Column("version", sa.String(36), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_knowledge_verifications_project_id", _TABLE, ["project_id"])


def _refuse_data_loss() -> None:
    # Lock before looking: a row committed between the check and the drop would be lost.
    found = f"EXISTS (SELECT 1 FROM {_TABLE})"
    if op.get_context().dialect.name == "postgresql":
        # The server checks, so a script rendered with --sql refuses as well.
        op.execute(f"LOCK TABLE {_TABLE} IN ACCESS EXCLUSIVE MODE")
        # A transaction snapshot taken before the lock can miss a writer that has just committed.
        op.execute(
            "DO $$ BEGIN IF current_setting('transaction_isolation') NOT IN ('read committed', 'read uncommitted') "
            "THEN RAISE EXCEPTION 'Downgrade refused: use READ COMMITTED for the migration'; END IF; "
            f"IF {found} THEN RAISE EXCEPTION '{_REFUSAL}'; END IF; END $$"
        )
        return
    if op.get_context().as_sql:
        raise RuntimeError("Downgrade refused: an offline SQLite script cannot check for stored data")
    # Matches no row, but starts the transaction and takes SQLite's writer lock.
    op.execute(f"UPDATE {_TABLE} SET case_id = case_id WHERE 1 = 0")
    if op.get_bind().scalar(sa.text(f"SELECT {found}")):
        raise RuntimeError(_REFUSAL)


def downgrade() -> None:
    _refuse_data_loss()
    op.drop_table(_TABLE)
