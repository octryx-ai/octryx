"""Install the standalone example in an isolated directory. No provider registry is patched."""

import hashlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from zipfile import ZipFile

from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[3]
SDK = BACKEND / "connector-sdk"
EXAMPLE = SDK / "examples" / "fieldnotes"


def _wheel(root):
    # A plain wheel assembled from the example's actual metadata and files. CI needs no build index or setuptools.
    config = tomllib.loads((EXAMPLE / "pyproject.toml").read_text())
    project = config["project"]
    package, = config["tool"]["setuptools"]["packages"]
    name, version = project["name"], project["version"]
    stem = f"{name.replace('-', '_')}-{version}"
    wheel = root / f"{stem}-py3-none-any.whl"
    entry = project["entry-points"]["octryx.providers"]["fieldnotes"]
    info = f"{stem}.dist-info"
    with ZipFile(wheel, "w") as archive:
        for source in (EXAMPLE / package).glob("*.py"):
            archive.write(source, f"{package}/{source.name}")
        archive.writestr(f"{info}/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n")
        archive.writestr(f"{info}/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        archive.writestr(f"{info}/entry_points.txt", f"[octryx.providers]\nfieldnotes = {entry}\n")
        record = f"{info}/RECORD"
        archive.writestr(record, "".join(f"{path},,\n" for path in [*archive.namelist(), record]))
    return wheel


def _cli(env, *args):
    return subprocess.run([sys.executable, "-B", "-m", "octryx_connectors.cli", "provider", *args],
                          cwd=BACKEND, env=env, text=True, capture_output=True, timeout=120)


def test_all_installed_native_contracts_match_their_consumers():
    from importlib.metadata import entry_points

    from octryx_connectors.contracts import validate_provider

    from app.connector_registry import providers

    external = {entry.name: entry.module for entry in entry_points(group="octryx.providers")}
    for key, spec in providers().items():
        validate_provider(spec, external.get(key, f"app.connector_packs.{key}"))


def test_install_exercise_and_remove_example(tmp_path):
    target, book = tmp_path / "installed", tmp_path / "notes.json"
    wheel = _wheel(tmp_path)
    book.write_text(json.dumps({
        "workspace": "w1", "repository": "https://example.org/team/project",
        "notes": [{"id": "FN-1", "title": "Decision", "text": "Keep a stable API."},
                  {"id": "FN-2", "title": "Update", "text": "Add a test."}],
    }))
    paths = [str(SDK / "src"), str(target), os.environ.get("PYTHONPATH", "")]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=os.pathsep.join(filter(None, paths)),
               FIELDNOTES_CATALOG=str(book))
    install = ("install", wheel, "--target", target, "--sha256")
    assert _cli(env, *install, "0" * 64).returncode and not target.exists()
    done = _cli(env, *install, hashlib.sha256(wheel.read_bytes()).hexdigest())
    assert done.returncode == 0, done.stderr
    checked = _cli(env, "check", "fieldnotes")
    assert checked.returncode == 0 and checked.stdout.count("@1") == 5, checked.stderr
    active = run_python_probe(_ACTIVE, cwd=BACKEND, env=env)
    assert active.returncode == 0, active.stderr[-2500:]
    assert _cli(env, "remove", "other", "--target", target).returncode and target.exists()
    extra = target / "unmanaged.txt"
    extra.write_text("preserve")
    assert _cli(env, "remove", "fieldnotes", "--target", target).returncode and extra.read_text() == "preserve"
    extra.unlink()
    removed = _cli(env, "remove", "fieldnotes", "--target", target)
    assert removed.returncode == 0 and not target.exists(), removed.stderr
    absent = run_python_probe(_ABSENT, cwd=BACKEND, env=env)
    assert absent.returncode == 0, absent.stderr[-2500:]


_ABSENT = """
from app.connector_registry import providers
from app.services.knowledge.sources.sync.kinds import KINDS
from app.services.workflow_runs.platform.availability import condition_available
assert "fieldnotes" not in providers() and "fieldnotes" not in KINDS
assert not condition_available("fieldnotes.state")
"""


_ACTIVE = """
import asyncio
from types import SimpleNamespace as Row
from unittest.mock import AsyncMock, patch
from app.connector_registry import providers
from app.models.runtime.trigger_work_items import item_source
from app.services.workflow_runs.triage_routing import is_incident
from app.services.workflow_runs.platform.availability import condition_rules
from app.services.knowledge.sources.sync.config import validate_config
from app.services.knowledge.sources.sync.connections import resolve_connection
from app.services.knowledge.sources.sync.config_within import scope_within_connection
from app.services.knowledge.sources.sync.kinds import BuildRequest, connector_kind
from app.services.pr_review_bot.spec_context import linked_pages
from app.services.code_intelligence.work_evidence import Reference, Remote, _remote_evidence

async def exercise():
    assert "fieldnotes" in providers()
    item = Row(source_type="fieldnotes", source_key="FN-1", issue_type="escalation", project_id="w1",
               work_state="ready", description="")
    run = Row(project_id="w1", work_item_id="work-1")
    db = Row(get=AsyncMock(return_value=item))
    assert is_incident(item) and item_source(item, set()) == ("fieldnotes", True)
    rules = condition_rules("fieldnotes.state")
    event = Row(ticket_key="FN-1", work_state="ready")
    assert rules.matches(event, {"ticket_key":"FN-1", "work_state":"ready"})
    assert await rules.observed(db, run, "fieldnotes.state", {"work_state":"ready"})
    config = validate_config(connector_key="notes", kind="fieldnotes", fieldnotes_ids=["FN-1", "FN-2"])
    book = await resolve_connection(db, kind="fieldnotes", project_id="w1", scope=config.scope)
    assert scope_within_connection("fieldnotes", config.scope, book)
    assert not scope_within_connection("fieldnotes", {"fieldnotes_ids":["FN-3"]}, book)
    connector = connector_kind("fieldnotes").build(BuildRequest(book, Row(scope=config.scope, project_id="w1")))
    first = await connector.list_items(None, limit=1)
    last = await connector.list_items(first.next_token, limit=1)
    assert last.next_token is None and last.items[0].external_id == "FN-2"
    assert (await connector.fetch(first.items[0])).data == b"Keep a stable API."
    pages, warnings = await linked_pages(db, run, set())
    assert not warnings and pages == [{"page":"FN-1","title":"Decision","text":"Keep a stable API."}]
    run.project_id = "w2"
    assert not (await linked_pages(db, run, set()))[0]
    assert not await rules.observed(db, run, "fieldnotes.state", {"work_state":"ready"})
    ref = Reference("r", "FN-1")
    remote = Remote("https://example.org/team/project", "")
    user = Row(id="reader")
    with patch("app.services.work_item_scope.work_scope_project_ids", new=AsyncMock(return_value={"w1"})) as scope:
        found, incomplete = await _remote_evidence(db, user, "w1", [ref], {"r":remote})
        scope.assert_awaited_once_with(db, user)
        assert not incomplete and found[ref].link == ("source_url", remote.url + "/notes/FN-1")
        assert not (await _remote_evidence(db, user, "w2", [ref], {"r":remote}))[0]
        scope.return_value = set()
        assert not (await _remote_evidence(db, user, "w1", [ref], {"r":remote}))[0]

asyncio.run(exercise())
"""
