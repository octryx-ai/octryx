"""Answer corrections: a person's cited replacement of a quoted statement, private until they confirm it."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0035answer_corrections"
down_revision: str | None = "a0034integration_catalog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "knowledge_answer_corrections"
_REFUSAL = "Downgrade refused: knowledge_answer_corrections holds data"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.String(36), sa.ForeignKey("messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("correction", sa.Text(), nullable=False),
        sa.Column("evidence_key", sa.String(128), nullable=False),
        sa.Column("answer_hash", sa.String(64), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("category", sa.String(20), nullable=False, server_default="other"),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint(
            "message_id", "user_id", "project_id", "fingerprint", name="uq_knowledge_answer_corrections_content"
        ),
        sa.CheckConstraint("state IN ('draft', 'confirmed')", name="ck_knowledge_answer_corrections_state"),
        sa.CheckConstraint(
            "category IN ('cause', 'value', 'validity', 'source', 'other')",
            name="ck_knowledge_answer_corrections_category",
        ),
    )
    op.create_index("ix_knowledge_answer_corrections_workspace", _TABLE, ["project_id", "state", "evidence_key"])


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
    op.execute(f"UPDATE {_TABLE} SET id = id WHERE 1 = 0")
    if op.get_bind().scalar(sa.text(f"SELECT {found}")):
        raise RuntimeError(_REFUSAL)


def downgrade() -> None:
    _refuse_data_loss()
    op.drop_table(_TABLE)
