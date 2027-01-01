from __future__ import annotations

import pytest
import sqlalchemy as sa

from app.services.work_role_seeds.catalog import DELIVERY, SEED_FUNCTIONS
from tests.alembic_model_parity_support import DIALECTS, migrated_database

PREVIOUS = "a0036verification"
REVISION = "a0037delivery_description"
CURRENT = next(seed.description for seed in SEED_FUNCTIONS if seed.key == DELIVERY)
ROW = " FROM work_role_functions WHERE key = 'delivery' AND scope_key = 'global'"


def _row(connection):
    return dict(connection.execute(sa.text("SELECT *" + ROW)).mappings().one())


@pytest.mark.parametrize("dialect", DIALECTS)
def test_only_the_original_delivery_description_changes(dialect, tmp_path, monkeypatch):
    with migrated_database(dialect, tmp_path, revision=PREVIOUS) as database:
        original = database.run(_row)
        assert original["description"] != CURRENT
        database.migrate(monkeypatch, revision=REVISION)
        assert database.run(_row) == {**original, "description": CURRENT}
        database.migrate(monkeypatch, revision=PREVIOUS, down=True)
        assert database.run(_row) == original


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("edit", ("description = 'Custom'", "tools_json = '[]'", "version = 2"))
def test_edited_delivery_is_preserved_in_both_directions(dialect, edit, tmp_path, monkeypatch):
    with migrated_database(dialect, tmp_path, revision=PREVIOUS) as database:
        statement = sa.text(f"UPDATE work_role_functions SET {edit} WHERE key = 'delivery'")
        database.run(lambda connection: connection.execute(statement))
        changed = database.run(_row)
        database.migrate(monkeypatch, revision=REVISION)
        assert database.run(_row) == changed
        database.migrate(monkeypatch, revision=PREVIOUS, down=True)
        assert database.run(_row) == changed
