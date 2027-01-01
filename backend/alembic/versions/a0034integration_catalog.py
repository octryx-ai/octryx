"""Catalog integrations per Workspace: the manifest version it consented to, its settings, permissions and revision."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a0034integration_catalog"
down_revision: str | None = "a0033pack_draft_workspace"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "workspace_integration_entries"
_REFUSAL = "Downgrade refused: workspace_integration_entries holds data"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("integration_key", sa.String(80), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("manifest_digest", sa.String(64), nullable=False),
        sa.Column("version", sa.String(40), nullable=False),
        sa.Column("settings_json", sa.JSON(), nullable=False),
        sa.Column("capabilities_json", sa.JSON(), nullable=False),
        sa.Column("permissions_json", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("workspace_id", "integration_key", name="uq_workspace_integration_entries_key"),
    )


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
