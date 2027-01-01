"""Connector services share leaf contracts and injected checks instead of importing each other in a circle."""

from __future__ import annotations

import ast
import logging
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.services as services
from app.models import DatabaseConnector
from app.services import change_preview, connection_test_result, database_tool_service
from app.services.connector_health import ConnectorHealthWorker, refresh_all_connector_health
from app.services.connector_test import failure
from app.services.database_tool import query_runs
from app.services.database_tool.health import test_and_record_database as check_and_record
from app.services.outbound_egress import EgressRefusedError
from app.services.tool_call_approval_ref import approval_ref_for
from app.services.tool_run_redaction import redacted_audit_value, redacted_run_error

SERVICES = Path(services.__file__).parent
LEAVES = ("connection_test_result", "tool_call_approval_ref", "tool_run_redaction")


# Every ``app.services`` child the owner imports, lazy imports included.
def _imported_services(owner: str) -> set[str]:
    root = SERVICES / owner
    found: set[str] = set()
    for path in sorted(root.rglob("*.py")) if root.is_dir() else [root.with_suffix(".py")]:
        package = ("app", "services", *path.relative_to(SERVICES).parts[:-1])
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = list(package[: len(package) - node.level + 1]) if node.level else []
                base += (node.module or "").split(".") if node.module else []
                names = [".".join([*base, alias.name]) for alias in node.names]
            else:
                continue
            found.update(name.split(".")[2] for name in names if name.startswith("app.services."))
    return found - {owner}


@pytest.mark.parametrize(("source", "target"), [
    ("connector_health", "database_tool"),
    ("connector_health", "database_tool_service"),
    ("database_tool", "database_tool_service"),
    ("database_tool_service", "connector_test"),
    ("rest_connector", "change_preview"),
    ("rest_connector", "database_tool"),
])
def test_a_removed_dependency_stays_removed(source, target):
    assert target not in _imported_services(source)


@pytest.mark.parametrize("leaf", LEAVES)
def test_a_shared_contract_depends_on_no_service(leaf):
    assert _imported_services(leaf) == set()


async def _database(db) -> DatabaseConnector:
    connector = DatabaseConnector(id=str(uuid.uuid4()), name=f"db-{uuid.uuid4().hex[:6]}", db_type="postgresql",
                                  connection_config={"host": "db.invalid"}, is_active=True)
    db.add(connector)
    await db.commit()
    return connector


@pytest.mark.asyncio
async def test_the_worker_runs_the_injected_database_check(db, monkeypatch):
    connector = await _database(db)
    probed: list[str] = []

    async def unreachable(_db, connector_id):
        probed.append(connector_id)
        return {"ok": False, "summary": "Host not reachable"}

    async def no_connector_test(_name, _config):
        return {"ok": True, "summary": "reachable"}

    monkeypatch.setattr(database_tool_service, "test_database_connector", unreachable)
    worker = ConnectorHealthWorker(
        async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False),
        run_connection_test=no_connector_test,
        refresh_databases=database_tool_service.refresh_due_database_health,
    )
    results = await worker.run_once()

    assert probed == [connector.id]
    row = next(item for item in results if item["connector_name"] == f"database:{connector.id}")
    assert (row["status"], row["error"]) == ("error", "Host not reachable")
    await worker.run_once()
    assert probed == [connector.id], "the second tick is inside the backoff window"


@pytest.mark.asyncio
async def test_the_database_check_is_switched_off_only_explicitly_and_never_silently(db, caplog):
    connector = await _database(db)
    factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)
    with pytest.raises(TypeError, match="refresh_databases"):
        ConnectorHealthWorker(factory, run_connection_test=None)
    with pytest.raises(TypeError, match="refresh_databases"):
        await refresh_all_connector_health(db, run_connection_test=None)
    with caplog.at_level(logging.WARNING, logger="app.services.connector_health.service"):
        worker = ConnectorHealthWorker(factory, run_connection_test=None, refresh_databases=None)
    assert "managed databases are not checked" in caplog.text
    assert f"database:{connector.id}" not in [row["connector_name"] for row in await worker.run_once()]


@pytest.mark.asyncio
async def test_the_database_check_accepts_an_explicit_probe(db):
    connector = await _database(db)

    async def reachable(_db, _connector_id):
        return {"ok": True, "summary": "reachable"}

    result = await check_and_record(db, connector.id, probe=reachable)
    assert result["ok"] is True
    assert result["health"]["status"] == "ok"


def test_an_egress_refusal_keeps_its_own_reason():
    refused = failure.exception_failure("jira", EgressRefusedError("private_address_not_allowlisted"))
    assert refused["reason"] == "egress_refused"
    assert failure.exception_failure("jira", httpx.ConnectError("x"))["reason"] == "transport_error"
    assert connection_test_result.exception_failure("Database", TimeoutError())["reason"] == "timeout"


def test_the_gate_record_is_taken_once_by_the_audit_row():
    context = SimpleNamespace(approval_refs={})
    change_preview.record_approval_ref(context, "rest__a__b", {"id": 1}, approval_id="ap-1", write_plan_id=None)
    assert approval_ref_for(context, "rest__a__b", {"id": 2}) == {}
    assert approval_ref_for(context, "rest__a__b", {"id": 1}) == {"approval_id": "ap-1"}
    assert approval_ref_for(context, "rest__a__b", {"id": 1}) == {}


def test_database_and_rest_audit_rows_are_redacted_alike():
    text = "postgres://user:pw@host/db password=hunter2 ghp_abcdefgh12345 " + "x" * 600
    cleaned = redacted_run_error(text)
    assert cleaned.startswith("postgres://[redacted]@host/db password=[redacted] ghp[redacted]")
    assert len(cleaned) == 500 and cleaned.endswith("...")
    assert query_runs.sanitize_database_query_tool_error(text) == cleaned
    value = {"api_key": "k", "rows": list(range(9)), "deep": {"a": {"b": {"c": 1}}}}
    expected = {"api_key": "[redacted]", "rows": [0, 1, 2, 3, 4], "deep": {"a": {"b": {"c": "[truncated]"}}}}
    assert redacted_audit_value(value) == expected
    assert query_runs.safe_database_query_audit_value(value) == expected


@pytest.mark.asyncio
async def test_the_database_names_keep_their_arguments_and_can_be_overridden(monkeypatch):
    assert query_runs.sanitize_database_query_tool_error("x" * 30, max_length=10) == "xxxxxxx..."
    assert query_runs.safe_database_query_audit_value({"a": 1}, depth=4) == "[truncated]"

    async def flush():
        return None

    run = SimpleNamespace(started_at=None, evidence_json={})
    monkeypatch.setattr(query_runs, "sanitize_database_query_tool_error", lambda _message: "replaced error")
    monkeypatch.setattr(query_runs, "safe_database_query_audit_value", lambda _row: "replaced row")
    await query_runs.fail_database_query_tool_run(
        SimpleNamespace(flush=flush), run=run, message="raw", category="query_execution_failed", retryable=False
    )
    assert run.error == "replaced error"
    assert query_runs.bounded_row_preview([{"a": 1}]) == ["replaced row"]


@pytest.mark.asyncio
async def test_the_facade_probe_opens_the_engine_it_is_overridden_with(monkeypatch):
    opened: list[str] = []

    async def refused_engine(_db, connector_id):
        opened.append(connector_id)
        return SimpleNamespace(connect=_refuse)

    def _refuse():
        raise ConnectionError("postgres://user:pw@host/db")

    monkeypatch.setattr(database_tool_service, "open_connector_engine", refused_engine)
    result = await database_tool_service.test_database_connector(None, "connector-1")
    assert opened == ["connector-1"]
    assert (result["ok"], result["reason"], result["error_type"]) == (False, "transport_error", "ConnectionError")
    assert "pw@host" not in str(result)


async def test_database_probe_preserves_egress_denials(monkeypatch):
    def refused():
        raise EgressRefusedError("private_address_not_allowlisted")

    async def engine(_db, _connector_id):
        return SimpleNamespace(connect=refused)

    monkeypatch.setattr(database_tool_service, "open_connector_engine", engine)
    result = await database_tool_service.test_database_connector(None, "connector-1")
    assert result["reason"] == "egress_refused"
    assert "private_address_not_allowlisted" not in str(result)
