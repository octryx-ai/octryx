"""Work sources are composed by the host: shipped manifest, installed entry points, nothing named in Work."""

from __future__ import annotations

import sys
from importlib.metadata import EntryPoint
from pathlib import Path
from types import ModuleType

import pytest
from fastapi import HTTPException

from app import work_sources
from app.services.secure_work.intake import registry as intake_registry
from app.services.secure_work.intake.registry import (
    GENERIC_SYNC_TASK_TYPE,
    SourceContractError,
    SourceEntry,
    SourceRegistrationError,
    SourceRegistry,
    use_registry,
)

ADAPTER_MODULE = "acme_work_adapter"


class AcmeSource:
    source_type = "acme"
    label = "Acme"
    connector = None
    key_field = None
    what_keys = ()
    analyzes_after_sync = False

    def _unused(self, *args, **kwargs):
        raise AssertionError("resolving a source calls none of its operations")

    scope_key = wants_auto_analysis = draft_what = save = discover = count = _unused
    require_connection = preview = sync = reschedule = run_scheduled = _unused


def _entry(source_type="acme", task_type=GENERIC_SYNC_TASK_TYPE, module=f"{ADAPTER_MODULE}:SOURCE"):
    return SourceEntry(source_type, "Acme", task_type, module)


@pytest.fixture
def adapter(monkeypatch):
    module = ModuleType(ADAPTER_MODULE)
    module.SOURCE, module.ENTRY = AcmeSource(), _entry()
    monkeypatch.setitem(sys.modules, ADAPTER_MODULE, module)
    return module


@pytest.fixture
def installed(monkeypatch):
    def install(*rows):
        points = [EntryPoint(name, value, work_sources.ENTRY_POINT_GROUP) for name, value in rows]
        monkeypatch.setattr(work_sources, "entry_points", lambda *, group: [p for p in points if p.group == group])
        return intake_registry.host_registry()

    return install


def test_the_registry_names_no_provider():
    text = Path(intake_registry.__file__).read_text(encoding="utf-8").lower()
    assert [name for name in ("jira", "servicenow", "custom_rest") if name in text] == []


def test_an_empty_registry_has_no_source_and_still_knows_the_generic_task():
    with use_registry(SourceRegistry()):
        assert intake_registry.source_types() == () and intake_registry.source_for("jira") is None
        assert intake_registry.sync_task_types() == {GENERIC_SYNC_TASK_TYPE}
        with pytest.raises(HTTPException) as refused:
            intake_registry.require_source("jira")
        assert refused.value.status_code == 422
    assert "jira" in intake_registry.source_types()


def test_the_host_registry_keeps_the_shipped_sources_in_order(installed):
    shipped = installed()
    assert shipped.source_types() == ("jira", "servicenow", "custom_rest")
    for source_type in shipped.source_types():
        assert shipped.source_for(source_type).source_type == source_type


def test_composing_loads_no_shipped_adapter(installed, monkeypatch):
    monkeypatch.setattr(intake_registry, "_load", lambda entry: pytest.fail(f"loaded {entry.source_type}"))
    assert installed().entry_of(" JIRA ").label == "Jira"


def test_an_installed_adapter_joins_through_its_entry_point_alone(adapter, installed):
    with use_registry(installed(("acme", f"{ADAPTER_MODULE}:ENTRY"))):
        assert intake_registry.source_types()[-1] == "acme"
        assert intake_registry.require_source("Acme") is adapter.SOURCE


def test_an_absent_shipped_adapter_is_no_source_but_its_tasks_stay_intake_tasks(installed, monkeypatch):
    monkeypatch.setattr(intake_registry, "SHIPPED_WORK_SOURCES", (
        ("gone", "Gone", "secure_work_gone_sync", "app.services.secure_work.gone.intake_source:SOURCE"),))
    composed = installed()
    assert composed.source_types() == () and composed.source_for("gone") is None
    assert composed.entry_for_task_type("secure_work_gone_sync") is None
    assert "secure_work_gone_sync" in composed.sync_task_types()
    assert composed.declared_source_types() == ("gone",)


def test_an_entry_point_whose_package_is_gone_is_skipped(installed, caplog):
    assert "acme" not in installed(("acme", "acme_not_installed:ENTRY")).source_types()
    assert "work_source_package_missing" in caplog.text


def test_a_broken_dependency_of_an_adapter_is_not_reported_as_absent(tmp_path, monkeypatch):
    (tmp_path / "acme_broken.py").write_text("import acme_missing_dependency\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    broken = SourceRegistry([_entry(module="acme_broken:SOURCE")])
    with pytest.raises(ModuleNotFoundError, match="acme_missing_dependency"):
        broken.source_for("acme")


def test_a_repeated_identical_registration_is_harmless_and_any_other_is_refused():
    sources = SourceRegistry([_entry()])
    sources.register(_entry())
    assert sources.declared_source_types() == ("acme",)
    with pytest.raises(SourceRegistrationError, match="acme"):
        sources.register(_entry(module="elsewhere:SOURCE"))


def test_two_sources_cannot_share_a_dedicated_task_type():
    sources = SourceRegistry([_entry(task_type="acme_sync")])
    with pytest.raises(SourceRegistrationError, match="acme_sync"):
        sources.register(_entry("other", task_type="acme_sync", module="other:SOURCE"))
    sources.register(_entry("third", module="third:SOURCE"))
    sources.register(_entry("fourth", module="fourth:SOURCE"))


@pytest.mark.parametrize("entry", [
    _entry(""), _entry(" acme"), _entry("Acme"), _entry("platform"), _entry(task_type=""),
    _entry(module="acme"), _entry(module=":SOURCE"), _entry(module="acme:"), _entry(module=".acme:SOURCE"),
])
def test_an_ambiguous_entry_is_refused(entry):
    with pytest.raises(SourceRegistrationError):
        SourceRegistry([entry])


def test_an_installed_adapter_cannot_take_over_a_shipped_source(adapter, installed):
    adapter.ENTRY = _entry("jira")
    with pytest.raises(SourceRegistrationError, match="jira"):
        installed(("jira", f"{ADAPTER_MODULE}:ENTRY")).source_types()


@pytest.mark.parametrize("published", [_entry("other"), _entry(task_type="agent_run"), object()])
def test_an_installed_entry_must_match_its_name_and_use_the_generic_task(adapter, installed, published):
    adapter.ENTRY = published
    with pytest.raises(SourceRegistrationError):
        installed(("acme", f"{ADAPTER_MODULE}:ENTRY")).source_types()


def test_a_source_that_breaks_the_contract_is_refused(adapter):
    adapter.SOURCE = object()
    with pytest.raises(SourceContractError):
        SourceRegistry([_entry()]).source_for("acme")
    adapter.SOURCE = AcmeSource()
    adapter.SOURCE.source_type = "other"
    with pytest.raises(SourceContractError):
        SourceRegistry([_entry()]).source_for("acme")


def test_write_back_is_provided_whole_or_not_at_all(adapter):
    adapter.SOURCE.state_sync_driver = lambda *args, **kwargs: None
    with pytest.raises(SourceContractError, match="write-back"):
        SourceRegistry([_entry()]).source_for("acme")
    adapter.SOURCE.will_write = adapter.SOURCE.write_effects = lambda *args: None
    assert SourceRegistry([_entry()]).source_for("acme") is adapter.SOURCE
