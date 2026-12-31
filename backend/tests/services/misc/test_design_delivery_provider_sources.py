"""Design delivery sync reaches only installed providers, and refuses a stale selection before any work."""

import importlib
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app import connector_registry
from app.models import DesignTraceSyncTemplate, Project, Task
from app.services.design_delivery_sync import (
    create_design_trace_sync_workflow_task,
    list_design_trace_sync_templates,
    list_project_design_trace_sync_templates,
    run_design_trace_sync_workflow,
    update_project_design_trace_sync_workflows,
    upsert_project_design_trace_sync_template,
)
from app.services.design_delivery_sync.fetch import fetch_delivery_source_items_with_status
from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[3]
PACKS = BACKEND / "app" / "connector_packs"

_PROBE = """
import asyncio, sys
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

import app.connector_registry as registry
registry.PACKS = Path(sys.argv[1])
registry.entry_points = lambda **kwargs: ()
registry.providers.cache_clear()
import app.connector_packs as host
host.__path__ = [sys.argv[1]]

import httpx
import app.services.design_delivery_sync as sync
from app.services.design_delivery_sync import provider_selection, scm_common, service
from app.services.design_delivery_sync.fetch import fetch_delivery_source_items_with_status
from app.services.design_delivery_sync.runner_common import load_sync_base
from app.services.design_delivery_sync.sources import delivery_sources

def reached(*args, **kwargs):
    raise AssertionError("credentials or HTTP reached")

scm_common.get_tool_config = scm_common.resolve_secret_refs = reached
httpx.AsyncClient = reached
ALL = ("github", "bitbucket", "gitlab")
present = sys.argv[2:]
assert list(delivery_sources()) == present
for row in sync.list_design_trace_sync_templates() + sync.normalize_design_trace_sync_workflows([]):
    assert row["providers"] == [key for key in present if key != "gitlab"]

def refused(call):
    try:
        asyncio.run(call())
    except ValueError:
        return True
    return False

for key in ALL:
    module = f"app.services.design_delivery_sync.{key}_fetch"
    assert (find_spec(module) is not None) == (key in present), key
    for owner in (sync, service):
        assert hasattr(owner, f"fetch_{key}_releases") == (key in present), key
    if key in present:
        continue
    assert module not in sys.modules
    repo = SimpleNamespace(provider=key, name="r", id="1", remote_url="https://host.example/a/b.git")
    outcome = asyncio.run(fetch_delivery_source_items_with_status(
        None, repo=repo, source_kind="release", limit_per_repository=5, allowed_providers=set(ALL)))
    assert outcome.items == [] and outcome.failure["category"] == "provider_unavailable"
    assert refused(lambda: scm_common.resolved_provider_config(None, key))
    assert refused(lambda: load_sync_base(None, project_id="p", providers=[key]))
    assert provider_selection.visible_selection([key]) == {"providers": [], "needs_configuration": True}
print("PROBE ok")
"""


@pytest.mark.parametrize("keys", [(), ("github",), ("gitlab",), ("github", "bitbucket", "gitlab")])
def test_only_installed_packs_offer_a_source(tmp_path, keys):
    root = tmp_path / "packs"
    root.mkdir()
    shutil.copyfile(PACKS / "settings.py", root / "settings.py")
    for key in keys:
        shutil.copytree(PACKS / key, root / key, ignore=shutil.ignore_patterns("__pycache__"))
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/none.db"}
    result = run_python_probe(_PROBE, str(root), *keys, cwd=BACKEND, env=env)
    assert result.returncode == 0, result.stderr[-3000:]
    assert "PROBE ok" in result.stdout


@pytest.mark.parametrize("key", ["github", "bitbucket", "gitlab"])
def test_each_provider_owns_its_fetcher(key):
    module = importlib.import_module(f"app.services.design_delivery_sync.{key}_fetch")
    assert f"connector_packs/{key}/runtime/" in Path(module.__file__).as_posix()


@pytest.mark.parametrize(("provider", "remote", "expected"), [
    ("github", "git@github.com:acme/app.git", {"owner": "acme", "repo": "app"}),
    ("bitbucket", "https://git.example/scm/RIVER/ledger.git", {"project_key": "RIVER", "repo_slug": "ledger"}),
    ("gitlab", "https://git.example/group/sub/app.git", {"project_path": "group%2Fsub%2Fapp"}),
])
async def test_an_installed_provider_gets_its_repository_arguments(provider, remote, expected):
    calls = []

    async def fetch(_db, **kwargs):
        calls.append(kwargs)
        return [{"title": "one"}]

    outcome = await fetch_delivery_source_items_with_status(
        None, repo=SimpleNamespace(provider=provider, name="r", id="1", remote_url=remote), source_kind="release",
        limit_per_repository=5, allowed_providers={provider}, fetchers={f"fetch_{provider}_releases": fetch})
    assert outcome.items == [{"title": "one"}] and not outcome.failed
    assert calls == [{**expected, "limit": 5}]


def _uninstall(monkeypatch, key):
    remaining = {name: spec for name, spec in connector_registry.providers().items() if name != key}
    monkeypatch.setattr(connector_registry, "providers", lambda: remaining)


async def _project(db):
    return (await db.execute(select(Project).where(Project.name == "demo"))).scalar_one()


def _template(*providers, **extra):
    return {"id": "nightly_scan", "name": "Nightly", "source_kind": "release", "providers": list(providers), **extra}


async def test_a_stale_custom_template_is_refused_and_kept(db, monkeypatch):
    project_id = (await _project(db)).id
    await upsert_project_design_trace_sync_template(
        db, project_id=project_id, payload=_template("github", "bitbucket"))
    _uninstall(monkeypatch, "bitbucket")

    [shown] = await list_project_design_trace_sync_templates(db, project_id=project_id)
    assert shown["providers"] == ["github"] and shown["needs_configuration"] is True
    with pytest.raises(ValueError, match="not installed"):
        await run_design_trace_sync_workflow(db, project_id=project_id, workflow_id="nightly_scan")

    async def unreachable(*_args, **_kwargs):
        raise AssertionError("a refused workflow was scheduled")

    before = await db.scalar(select(func.count()).select_from(Task))
    with pytest.raises(ValueError, match="not installed"):
        await create_design_trace_sync_workflow_task(
            db, project_id=project_id, workflow_id="nightly_scan", user_id="u", create_task_func=unreachable,
            serialize_task_with_stats_func=unreachable, create_scheduler_func=unreachable,
            require_schedulable_cron_func=unreachable, payload={"cron_expression": "0 1 * * *"})
    assert await db.scalar(select(func.count()).select_from(Task)) == before

    # Saving the row as it was shown changes its name, not the recorded selection.
    await upsert_project_design_trace_sync_template(db, project_id=project_id, payload={**shown, "name": "Renamed"})
    row = (await db.execute(select(DesignTraceSyncTemplate).where(
        DesignTraceSyncTemplate.project_id == project_id))).scalar_one()
    assert row.name == "Renamed" and row.providers == ["github", "bitbucket"]

    decided = await upsert_project_design_trace_sync_template(
        db, project_id=project_id, payload=_template("github"))
    assert decided["providers"] == ["github"] and "needs_configuration" not in decided


async def test_a_new_selection_of_an_absent_provider_is_refused(db, monkeypatch):
    project_id = (await _project(db)).id
    _uninstall(monkeypatch, "bitbucket")
    with pytest.raises(ValueError, match="not installed"):
        await upsert_project_design_trace_sync_template(
            db, project_id=project_id, payload=_template("github", "bitbucket"))
    assert await list_project_design_trace_sync_templates(db, project_id=project_id) == []
    with pytest.raises(ValueError, match="not installed"):
        await update_project_design_trace_sync_workflows(
            db, project_id=project_id, workflows=[{"id": "releases", "providers": ["bitbucket"]}])
    assert all(item["providers"] == ["github"] for item in list_design_trace_sync_templates())


async def test_a_stale_built_in_workflow_never_falls_back_to_the_defaults(db, monkeypatch):
    project = await _project(db)
    await update_project_design_trace_sync_workflows(
        db, project_id=project.id, workflows=[{"id": "releases", "providers": ["bitbucket"]}])
    _uninstall(monkeypatch, "bitbucket")
    shown = await update_project_design_trace_sync_workflows(
        db, project_id=project.id, workflows=[{"id": "releases", "providers": [], "needs_configuration": True}])
    releases = next(item for item in shown if item["id"] == "releases")
    assert releases["providers"] == [] and releases["needs_configuration"] is True
    stored = next(item for item in project.config["design_trace_sync_workflows"] if item["id"] == "releases")
    assert stored["providers"] == ["bitbucket"] and "needs_configuration" not in stored
    with pytest.raises(ValueError, match="not installed"):
        await run_design_trace_sync_workflow(db, project_id=project.id, workflow_id="releases")
