"""An unreadable CI is never evidence of an absent build or a successful one."""

from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.services.flow_definitions import validate_flow_definition
from app.services.workflow_runs.platform import ci
from app.services.workflow_runs.watch import poll_watching_runs
from app.time_utils import utc_now
from tests.scripted_pool_support import scripted_pool  # noqa: F401
from tests.test_workflow_run_watch import _pr_run, _watching

pytestmark = pytest.mark.usefixtures("scripted_pool")


async def _watch(db, monkeypatch, conditions, *, minutes=20, params=None):
    definition = _watching(conditions, advance="auto", open_pr=False, params=params)
    assert validate_flow_definition(definition)["valid"]
    run, _, _ = await _pr_run(db, monkeypatch, definition)
    run.context = {**run.context, "head_sha": "abc123"}
    waiting = run.node_state["waiting"]
    target = {**waiting["target"], "branch": run.branch, "head_sha": "abc123"}
    run.node_state = {**run.node_state, "entered_at": (utc_now() - timedelta(minutes=minutes)).isoformat(),
                      "waiting": {**waiting, "target": target}}
    await db.commit()
    return run


def _reply(monkeypatch, result, error=None):
    async def dispatch(*args, **kwargs):
        return SimpleNamespace(ok=error is None, result=result, reason=error)

    monkeypatch.setattr(ci, "dispatch_tool", dispatch)


@pytest.mark.parametrize("code", [401, 403, 404])
async def test_unreadable_actions_wait_and_recover_on_the_same_commit(db, monkeypatch, code):
    run = await _watch(db, monkeypatch, ["ci.succeeded", "ci.failed"])
    _reply(monkeypatch, {}, f"Client error '{code}'")
    assert await poll_watching_runs(db) == 0
    assert run.node_state["waiting"]["reason"] == "github_actions_unreadable"
    assert run.context["ci"]["state"] == "unknown"
    assert str(code) in run.context["ci"]["reason"]
    build = {"name": "tests", "status": "completed", "conclusion": "success"}
    _reply(monkeypatch, {"workflow_runs": [{**build, "head_sha": "older"}]})
    assert await poll_watching_runs(db) == 0
    assert "reason" not in run.node_state["waiting"]
    _reply(monkeypatch, {"workflow_runs": [{**build, "head_sha": "abc123"}]})
    assert await poll_watching_runs(db) == 1
    assert run.context["watched"]["watch"]["condition"] == "ci.succeeded"


@pytest.mark.parametrize("error,body,minutes,expected", [
    ("403 Forbidden", {}, 20, 0), ("no Actions run: gateway failure", {}, 20, 0),
    (None, {}, 20, 0), (None, {"workflow_runs": []}, 1, 0),
    (None, {"workflow_runs": []}, 20, 1),
])
async def test_absence_has_its_own_explicit_exit(db, monkeypatch, error, body, minutes, expected):
    run = await _watch(db, monkeypatch, ["ci.succeeded", "ci.absent"], minutes=minutes)
    _reply(monkeypatch, body, error)
    assert await poll_watching_runs(db) == expected
    if expected:
        assert run.context["watched"]["watch"]["condition"] == "ci.absent"
        assert run.context["ci"]["state"] != "succeeded"


@pytest.mark.parametrize("provider,field", [("github", "workflow_runs"), ("gitlab", "pipelines"),
                                             ("bitbucket", "statuses")])
async def test_empty_lists_require_opt_in_and_failed_reads_never_qualify(monkeypatch, provider, field):
    run = SimpleNamespace(context={"head_sha": "abc123"}, branch="fix", repository=f"{provider}:org/repo")
    _reply(monkeypatch, {field: []})
    assert (await ci.read_ci_status(None, run, {})).no_build
    _reply(monkeypatch, {field: []}, "no pipeline")
    assert not (await ci.read_ci_status(None, run, {})).no_build


async def test_required_ci_never_skips_an_empty_response(db, monkeypatch):
    run = await _watch(db, monkeypatch, ["ci.succeeded"])
    _reply(monkeypatch, {"workflow_runs": []})
    assert await poll_watching_runs(db) == 0
    assert run.status == "waiting"


async def test_branch_watch_checks_the_named_workflow_even_without_a_pinned_commit(monkeypatch):
    run = SimpleNamespace(context={}, branch="fix", repository="github:org/repo")
    _reply(monkeypatch, {"workflow_runs": [{"name": "lint", "status": "completed", "conclusion": "success"}]})
    assert (await ci.read_ci_status(None, run, {"workflow": "tests"})).state != "succeeded"


@pytest.mark.parametrize("params", [{"workflow": "tests"}, {"target": "deploy"}, {"job": "build"}])
def test_absence_is_only_available_for_repository_watches(params):
    flow = _watching(["ci.succeeded", "ci.absent"], params=params, open_pr=False)
    assert "watch_ci_absent" in {error["code"] for error in validate_flow_definition(flow)["errors"]}


async def test_named_webhook_cannot_clear_an_access_error(db, monkeypatch):
    from app.services.workflow_runs.watch import deliver_event, matches
    from app.services.workflow_runs.watch_events import WatchEvent

    run = await _watch(db, monkeypatch, ["ci.succeeded"], params={"workflow": "tests"})
    _reply(monkeypatch, {}, "403 Forbidden")
    assert await poll_watching_runs(db) == 0
    _reply(monkeypatch, {}, "502 Bad Gateway")
    assert await poll_watching_runs(db) == 0
    target = run.node_state["waiting"]["target"]
    event = WatchEvent("ci.succeeded", "github", "acme/pay", branch=target["branch"], workflow="tests", sha="abc123")
    assert matches(event, target)
    assert await deliver_event(db, event, source="webhook") == []
    assert run.status == "waiting"


async def test_structured_access_error_without_a_commit(monkeypatch):
    run = SimpleNamespace(context={}, branch="fix", repository="github:org/repo")
    _reply(monkeypatch, {"status_code": 403}, "Forbidden")
    result = await ci.read_ci_status(None, run, {})
    assert result.access_error and not result.no_build
