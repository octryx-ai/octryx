"""Check that ConfigParser preserves literal percent signs in migration URLs."""

from pathlib import Path

from sqlalchemy.engine import make_url

from tests.alembic_model_parity_support import migrated_database


def test_migration_preserves_percent_in_database_path(tmp_path: Path) -> None:
    directory = tmp_path / "data%20store"
    directory.mkdir()
    with migrated_database("sqlite", directory) as database:
        assert list(directory.glob("*.db")) == [Path(make_url(database.url).database)]
