"""A host without provider packs: no provider route, module, repository host or event path, and records stay."""

from __future__ import annotations

import os
from pathlib import Path

from tests.fresh_interpreter_support import run_python_probe

BACKEND = Path(__file__).resolve().parents[3]

_EMPTY_HOST = """
import app.connector_registry as registry
registry.PACKS = "absent"
registry.entry_points = lambda **kwargs: ()
registry.providers.cache_clear()
import asyncio, sys
from importlib.util import find_spec
from types import SimpleNamespace
import app.connector_packs as host
host.__path__ = []
assert registry.providers() == {}
"""

_HTTP = _EMPTY_HOST + """
import httpx
import app.main
from starlette.routing import Match, Mount

application = app.main.app
WORK = "/api/v1/secure-work"
PROVIDER_ROUTES = (
    ("GET", WORK + "/servicenow-intake/w1", WORK + "/no-such-intake/w1"),
    ("GET", WORK + "/servicenow-intake/w1/limit-values", WORK + "/no-such-intake/w1/limit-values"),
    ("GET", WORK + "/servicenow-intake/w1/runs", WORK + "/no-such-intake/w1/runs"),
    ("POST", WORK + "/servicenow-intake/w1/preview", WORK + "/no-such-intake/w1/preview"),
    ("POST", WORK + "/servicenow-intake/w1/sync", WORK + "/no-such-intake/w1/sync"),
    ("POST", WORK + "/work-items/i1/servicenow-worknote", WORK + "/work-items/i1/no-such-action"),
)


def served(method, path):
    scope = {"type": "http", "method": method, "path": path, "root_path": "", "headers": []}
    return [route for route in application.routes
            if not isinstance(route, Mount) and route.matches(scope)[0] is not Match.NONE]


async def main():
    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    origin = "http://localhost:8000"
    async with httpx.AsyncClient(transport=transport, base_url=origin, headers={"Origin": origin}) as client:
        for method, path, unknown in PROVIDER_ROUTES:
            assert served(method, path) == [], (method, path)
            absent, control = await client.request(method, path), await client.request(method, unknown)
            assert 400 <= absent.status_code < 500, (path, absent.status_code)
            assert absent.status_code == control.status_code, (path, absent.status_code, control.status_code)
            assert "servicenow" not in absent.text.replace(path, "").lower()
        # The native Work list is still served: the empty host lost its providers, not Work.
        assert served("GET", WORK + "/work-items")
        assert (await client.get(WORK + "/work-items")).status_code in (401, 403)

asyncio.run(main())
"""

_SERVICES = _EMPTY_HOST + """
from app.models import WorkPullRequest
from app.services.pull_request_hosts.reader import read_pull_request_host
from app.services.secure_work.external_activity import link_connector_watcher_event_to_secure_work
from app.services.secure_work.intake.overview import content_sources, work_sources
from app.services.secure_work.pull_requests.host_target import connection_host
from app.services.secure_work.pull_requests.refresh import refresh_pull_request
from app.services.secure_work.repositories import hosts, run_repository
from app.services.workflow_runs.watch_events import ci_event
from fastapi import HTTPException

assert hosts.repository_connectors() == hosts.pull_request_providers() == ()
assert work_sources() == content_sources() == {}
assert connection_host("github", {}) == ""
assert run_repository._choose_connection() == "No repository provider is installed on this platform."
try:
    run_repository.clone_url("github", {}, "acme/pay")
except HTTPException as refused:
    assert (refused.status_code, refused.detail["code"]) == (409, "repository_provider_not_installed")
else:
    raise AssertionError("a clone URL without its provider")


from app.services.secure_work.intake.registry import entry_for_task_type, sync_task_types

for task_type in ("secure_work_jira_sync", "secure_work_servicenow_sync"):
    assert task_type in sync_task_types() and entry_for_task_type(task_type) is None  # refused, no agent turn
assert "agent_run" not in sync_task_types()


class NoDatabase:
    async def flush(self):
        pass

    def __getattr__(self, name):
        raise AssertionError(f"an absent provider reached the database: {name}")


async def main():
    db = NoDatabase()
    for provider in ("bitbucket", "github", "gitlab"):
        row = WorkPullRequest(provider=provider, pr_id="7", project_key="ACME", repository_slug="pay", status="open",
                              title="Kept", reviewers_json=[{"username": "alice"}])
        result = await refresh_pull_request(db, row, source="requested", read_host=read_pull_request_host)
        assert (result["ok"], result["error_code"]) == (False, "provider_unsupported")
        assert (row.provider, row.status, row.title, row.reviewers_json) == (
            provider, "open", "Kept", [{"username": "alice"}])
    for provider in ("bitbucket", "jira", "confluence", "knowledge"):
        event = SimpleNamespace(provider_type=provider, normalized_json={provider: {"key": "A-1"}})
        assert await link_connector_watcher_event_to_secure_work(db, watcher=None, event=event) == []

asyncio.run(main())
assert ci_event({"name": "deploy", "build": {"phase": "COMPLETED", "status": "SUCCESS", "number": 1}}, {}) is None

for module in ("app.services.jenkins_client", "app.services.bitbucket_pr_delivery",
               "app.services.secure_work.custom_rest", "app.services.secure_work.jira",
               "app.services.secure_work.servicenow", "app.services.secure_work.cicd.jenkins_client",
               "app.services.secure_work.coding.coding_pr_delivery"):
    spec = find_spec(module)
    assert spec is None or spec.origin is None, module  # a leftover ``__pycache__`` directory is no module
    assert module not in sys.modules, module
assert not [name for name in sys.modules if name.startswith("app.connector_packs.")]
"""


def _probe(code: str, tmp_path: Path) -> None:
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/empty.db"}
    result = run_python_probe(code, cwd=BACKEND, env=env)
    assert result.returncode == 0, result.stderr


def test_no_request_reaches_an_absent_provider(tmp_path):
    _probe(_HTTP, tmp_path)


def test_stored_records_and_events_of_an_absent_provider_fail_closed(tmp_path):
    _probe(_SERVICES, tmp_path)
