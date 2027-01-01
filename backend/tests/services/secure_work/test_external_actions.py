"""External writes stay identifiable after a worker or its enclosing transaction fails."""

from sqlalchemy import inspect

from tests.alembic_model_parity_support import migrated_database, requires_postgres


def test_migrated_database_has_a_single_outstanding_write_per_item(tmp_path):
    with migrated_database("sqlite", tmp_path) as database:
        from sqlalchemy import create_engine

        engine = create_engine(database.url.replace("+aiosqlite", ""))
        try:
            inspector = inspect(engine)
            assert "work_external_actions" in inspector.get_table_names()
            assert any(key["column_names"] == ["active_item_id"]
                       for key in inspector.get_unique_constraints("work_external_actions"))
        finally:
            engine.dispose()


def test_postgres_downgrade_locks_before_reading_pending_actions(monkeypatch):
    import importlib.util
    from pathlib import Path
    from types import SimpleNamespace

    import pytest

    path = Path(__file__).resolve().parents[3] / "alembic/versions/a0031work_external_actions.py"
    spec = importlib.util.spec_from_file_location("external_actions_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    calls = []

    def scalar(statement):
        calls.append(str(statement))
        return 1

    connection = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"), scalar=scalar)
    monkeypatch.setattr(migration.op, "get_bind", lambda: connection)
    monkeypatch.setattr(migration.op, "execute", lambda statement: calls.append(str(statement)))
    with pytest.raises(RuntimeError, match="pending external actions"):
        migration.downgrade()
    assert calls[0] == "LOCK TABLE work_external_actions IN ACCESS EXCLUSIVE MODE"
    assert calls[1].startswith("SELECT count(*)")



@requires_postgres
def test_postgres_external_actions_round_trip(tmp_path, monkeypatch):
    with migrated_database("postgresql", tmp_path, revision="a0031work_external_actions") as database:
        def table_exists(connection):
            return inspect(connection).has_table("work_external_actions")

        assert database.run(table_exists)
        database.migrate(monkeypatch, revision="a0030source_watches", down=True)
        assert not database.run(table_exists)
        database.migrate(monkeypatch, revision="a0031work_external_actions")
        assert database.run(table_exists)
