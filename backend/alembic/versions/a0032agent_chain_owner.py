"""Record which process drives an agent chain, so its chains can end when it dies."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0032agent_chain_owner"
down_revision: str | None = "a0031work_external_actions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "agent_chain_runs"
_REFUSAL = "Downgrade refused: agent_chain_runs.owner_process_id holds data"


def upgrade() -> None:
    # Existing rows keep NULL: their owner is unknown, and recovery judges them by age instead.
    op.add_column(_TABLE, sa.Column("owner_process_id", sa.String(36), nullable=True))


def _refuse_data_loss() -> None:
    # Lock before looking: a row committed between the check and the drop would be lost.
    found = f"EXISTS (SELECT 1 FROM {_TABLE} WHERE owner_process_id IS NOT NULL)"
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
    op.drop_column(_TABLE, "owner_process_id")
