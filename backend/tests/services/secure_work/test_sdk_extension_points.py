"""A connector can extend unrelated SDKs without a host-side provider list."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from octryx_connectors import Extension, Provider

from app import connector_registry as registry
from app.services.code_intelligence import work_evidence as evidence
from app.services.workflow_runs import failure
from app.services.workflow_runs.platform import availability


def test_package_local_modules_are_lazy_and_versioned(monkeypatch):
    spec = Provider(key="sample", label="Sample", extensions=(
        Extension("analysis.inspect", "inspect_v2", 2),
        Extension("workflow.rules", "rules"),
    ))
    installed = {"sample": spec}
    monkeypatch.setattr(registry, "providers", lambda: installed)
    monkeypatch.setattr(registry, "entry_points", lambda **kw: [SimpleNamespace(name="sample", module="local_pack")])
    monkeypatch.setattr(registry, "find_spec", lambda name: name.endswith(".inspect_v2") or None)
    loaded = []
    monkeypatch.setattr(registry, "import_module", lambda name: loaded.append(name) or name)
    load = registry.provider_modules.__wrapped__
    assert load("rules", point="analysis.inspect") == {}
    assert loaded == []
    assert load(point="analysis.inspect", version=2) == {"sample": "local_pack.inspect_v2"}
    with pytest.raises(ValueError, match="Missing workflow.rules"):
        load(point="workflow.rules")
    installed.clear()
    assert load(point="analysis.inspect", version=2) == {}
    assert loaded == ["local_pack.inspect_v2"]


def test_ambiguous_workflow_owners_do_not_depend_on_load_order(monkeypatch):
    rule = SimpleNamespace(CONDITIONS={"sample.changed": "state"})
    modules = {"first": rule, "second": rule}
    monkeypatch.setattr(registry, "provider_modules", lambda *a, **kw: modules)
    monkeypatch.setattr(availability, "provider_modules", registry.provider_modules)
    monkeypatch.setattr(availability, "providers", lambda: modules)
    assert failure.ticket_provider() is None
    with pytest.raises(ValueError, match="Ambiguous"):
        availability.condition_rules("sample.changed")


@pytest.mark.asyncio
async def test_only_a_unique_owner_may_read_selected_references(monkeypatch):
    ref = evidence.Reference("repo", "ref")
    origins = {"repo": evidence.Remote("https://example.org/project", "reports")}
    read = AsyncMock(return_value={"t": {"title": "Issue"}})
    reader = SimpleNamespace(locate=lambda *_: "t", read=read, source_url=lambda _: "https://example.org/issue")
    modules = {}
    monkeypatch.setattr(evidence, "provider_modules", lambda **kw: modules)
    args = (None, None, "workspace", [ref], origins)
    assert await evidence._remote_evidence(*args) == ({}, False)
    modules.update(first=reader, second=reader)
    assert await evidence._remote_evidence(*args) == ({}, True)
    modules["second"] = SimpleNamespace(locate=lambda *_: [])
    assert await evidence._remote_evidence(*args) == ({}, True)
    del modules["second"]
    assert await evidence._remote_evidence(*args[:-1], {}) == ({}, False)
    read.assert_not_awaited()
    found, incomplete = await evidence._remote_evidence(*args)
    assert found[ref].link == ("source_url", "https://example.org/issue") and not incomplete
    read.assert_awaited_once_with(None, None, "workspace", {"t"})
    reader.source_url = lambda _: "javascript:alert(1)"
    assert await evidence._remote_evidence(*args) == ({}, True)


def test_an_external_package_extends_multiple_sdks_and_can_be_removed(tmp_path):
    from pathlib import Path

    from tests.fresh_interpreter_support import run_python_probe

    package = tmp_path / "reports"
    metadata = tmp_path / "reports-1.0.dist-info"
    package.mkdir()
    metadata.mkdir()
    (metadata / "METADATA").write_text("Metadata-Version: 2.1\nName: reports\nVersion: 1.0\n")
    (metadata / "entry_points.txt").write_text("[octryx.providers]\nreports = reports:PROVIDER\n")
    (package / "__init__.py").write_text("""
from octryx_connectors import Extension, Provider
PROVIDER = Provider(key="reports", label="Reports", extensions=(
    Extension("workflow.rules", "rules"),
    Extension("review.specification", "specifications"),
    Extension("analysis.inspect", "detail", 2),
))
""")
    (package / "rules.py").write_text('CONDITIONS = {"reports.updated": "state"}\n')
    (package / "specifications.py").write_text('async def read_pages(db, run, names): return [], ["reader"]\n')
    (package / "detail.py").write_text("VERSION = 2\n")
    probe = """
import sys, asyncio
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from app import connector_registry as registry
registry.PACKS = Path(sys.argv[1]) / "empty"
points = registry.entry_points
registry.entry_points = lambda **kw: [p for p in points(**kw) if p.name == "reports"]
from app.services.workflow_runs.platform.availability import provider_conditions
from app.services.pr_review_bot.spec_context import linked_pages
present = sys.argv[2] == "installed"
assert provider_conditions() == ({"reports.updated": "state"} if present else {})
assert asyncio.run(linked_pages(None, None, set())) == ([], ["reader"] if present else [])
assert not registry.provider_modules(point="analysis.inspect", version=1)
assert "reports.detail" not in sys.modules
loaded = registry.provider_modules(point="analysis.inspect", version=2)
assert {k: m.VERSION for k, m in loaded.items()} == ({"reports": 2} if present else {})
"""
    for state in ("installed", "removed"):
        if state == "removed":
            disabled = tmp_path / "disabled"
            disabled.mkdir()
            package.rename(disabled / package.name)
            metadata.rename(disabled / metadata.name)
        result = run_python_probe(probe, str(tmp_path), state, cwd=Path(__file__).resolve().parents[3])
        assert result.returncode == 0, result.stderr
