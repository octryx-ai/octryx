"""The stored alert format has one owner, and workflow runs read it without the inbound alert service."""

from __future__ import annotations

import ast
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services import inbound_alert_contracts as contracts
from app.services import inbound_alert_format as normalize
from app.services.workflow_runs import alert_context

SERVICES = Path(contracts.__file__).parent
NOW = datetime(2026, 10, 15, 12, 0, tzinfo=UTC)


def _imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            found.update({base, *(f"{base}.{alias.name}" for alias in node.names)})
    return found


def test_workflow_runs_do_not_import_the_inbound_alert_service():
    offenders = [str(path.relative_to(SERVICES)) for path in sorted((SERVICES / "workflow_runs").rglob("*.py"))
                 if any("inbound_alerts" in name.split(".") for name in _imports(path))]
    assert offenders == []


def test_the_contract_depends_on_no_application_module():
    names = _imports(Path(contracts.__file__))
    assert not [name for name in names if name.startswith((".", "app"))]


@pytest.mark.parametrize("name", ["MAX_OCCURRENCES", "iso_instant", "parse_instant"])
def test_intake_and_run_context_share_the_one_definition(name):
    assert getattr(normalize, name) is getattr(contracts, name)
    assert getattr(alert_context, name) is getattr(contracts, name)


@pytest.mark.parametrize("value", [None, "", "  ", "not a date", "0001-01-01T00:00:00Z"])
def test_a_value_without_an_instant_reads_as_none(value):
    assert contracts.parse_instant(value) is None


def test_instants_are_read_and_written_in_utc():
    offset = datetime(2026, 10, 15, 14, 0, tzinfo=timezone(timedelta(hours=2)))
    assert contracts.iso_instant(offset) == "2026-10-15T12:00:00Z"
    for text in ("2026-10-15T12:00:00Z", "2026-10-15T14:00:00+02:00", "2026-10-15T12:00:00"):
        assert contracts.parse_instant(text) == NOW


def test_the_run_context_keeps_every_occurrence_intake_stores_and_no_more():
    alerts = [{"status": "firing", "fingerprint": f"{number:04d}", "startsAt": "2026-10-15T10:00:00Z",
               "labels": {"alertname": "Disk"}} for number in range(contracts.MAX_OCCURRENCES + 5)]
    stored = normalize.normalize_alert("alertmanager", {"alerts": alerts}).as_dict()
    kept = alert_context.alert_run_context({"alert": stored}, now=NOW)["alert"]["occurrences"]
    assert kept == stored["occurrences"] and len(kept) == contracts.MAX_OCCURRENCES

    oversized = {"occurrences": [*stored["occurrences"], ["extra", ""]]}
    bounded = alert_context.alert_run_context({"alert": oversized}, now=NOW)["alert"]["occurrences"]
    assert bounded == stored["occurrences"]
