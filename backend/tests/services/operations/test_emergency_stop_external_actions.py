"""An emergency stop holds a run's new external writes; reads, reconciliation and the retry after resume keep working."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.models import SafeModeState
from app.services.workflow_runs import platform_actions, server_wip
from app.services.workflow_runs.bugs import report as bug_report
from app.services.workflow_runs.documentation import publication_v2
from app.services.workflow_runs.platform import catalog, dispatch, jira, scm
from app.tools import registry
from tests.agent_definition_revision_fixtures import make_project
from tests.s1_publish_cloud_support import FakeCloudV2
from tests.s1_publish_run_support import publish, published_ready
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_run_action_root import _run

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
HELD = "emergency_stop"


async def _hold(db, project_id, **changes):
    state = SafeModeState(project_id=project_id, state="active", reason="ticket storm", **changes)
    db.add(state)
    await db.flush()
    return state


async def _lift(db, state):
    state.state = "off"
    await db.flush()


@pytest.fixture
def sent(monkeypatch):
    calls = []

    async def execute(tool, arguments, _context):
        calls.append(tool)
        return {"ticket_id": "BRD-99", "number": 7, "html_url": "https://scm.example.test/7", "id": "1"}

    monkeypatch.setattr(registry, "execute_tool_with_plugins", execute)
    return calls


async def _dispatch(db, run, tool, capability="deliver"):
    return await dispatch.dispatch_tool(db, run, tool, {}, capability_class=capability)


@pytest.mark.parametrize("tool", [
    "commit_and_push_github_repository_branch", "create_github_pull_request", "create_gitlab_merge_request",
    "create_bitbucket_branch", "create_jira_ticket", "add_jira_comment", "create_confluence_page",
    "update_confluence_page", "http_request", "a_tool_nobody_classified"])
async def test_a_new_external_write_is_held_and_runs_after_resume(db, tmp_path, sent, tool):
    run, _local, _root = await _run(db, tmp_path, "github")
    state = await _hold(db, run.project_id)
    held = await _dispatch(db, run, tool)
    assert (held.state, held.failure_class, held.result["code"]) == ("failed", dispatch.CLASS_PERMISSION, HELD)
    assert "emergency stop" in held.reason and sent == []
    await _lift(db, state)
    assert (await _dispatch(db, run, tool)).ok and sent == [tool]


async def test_reads_and_the_working_copy_stay_available(db, tmp_path, sent):
    run, _local, _root = await _run(db, tmp_path, "github")
    await _hold(db, run.project_id)
    reads = ["get_jira_ticket", "get_confluence_page", "list_github_pull_requests"]
    for tool in reads:
        assert (await _dispatch(db, run, tool)).ok  # the tool decides, not the class of its step
    assert (await _dispatch(db, run, "prepare_github_repository", "change")).ok
    assert (await _dispatch(db, run, "run_cli_command", "read_only")).ok
    assert sent == [*reads, "prepare_github_repository", "run_cli_command"]
    assert (await _dispatch(db, run, "run_cli_command")).result["code"] == HELD  # a command that may write


async def test_only_a_blocking_stop_of_this_workspace_or_the_platform_holds(db, tmp_path, sent):
    run, _local, _root = await _run(db, tmp_path, "github")
    await _hold(db, (await make_project(db)).id)
    watching = await _hold(db, run.project_id, block_new_runs=False)
    assert (await _dispatch(db, run, "add_jira_comment")).ok
    await _lift(db, watching)
    await _hold(db, None)
    assert (await _dispatch(db, run, "add_jira_comment")).result["code"] == HELD
    assert sent == ["add_jira_comment"]


async def test_the_typed_push_pull_request_and_comment_are_held(db, tmp_path, sent, monkeypatch):
    run, _local, _root = await _run(db, tmp_path, "github")
    await _hold(db, run.project_id)

    async def text(*_args):
        return "Findings"

    monkeypatch.setattr(jira, "run_text", text)
    for action, params in ((scm.push, {}), (scm.open_pr, {}), (jira.comment, {"text_from": "findings"})):
        outcome = await action(db, run, params)
        assert (outcome.failure_class, outcome.result.get("code")) == (dispatch.CLASS_PERMISSION, HELD), outcome
    assert not {"commit_and_push_github_repository_branch", "create_github_pull_request",
                "add_jira_comment"} & set(sent)


async def test_a_held_follow_up_link_is_still_owed_after_resume(db, tmp_path, sent):
    run, _local, _root = await _run(db, tmp_path, "github")
    run.context = {**run.context, "follow_up_issue": "BRD-99"}
    state = await _hold(db, run.project_id)
    params = {"follow_up": True, "issue_type": "Task", "project_key": "BRD"}
    assert (await jira.create_issue(db, run, params)).result["code"] == HELD
    assert not run.context.get("follow_up_linked")
    await _lift(db, state)
    assert (await jira.create_issue(db, run, params)).ok
    assert run.context["follow_up_linked"] and sent == ["add_jira_comment"]


async def test_a_held_bug_report_fails_instead_of_dropping_its_comment(db, tmp_path, sent):
    run, _local, _root = await _run(db, tmp_path, "github")
    await _hold(db, run.project_id)
    outcome = await bug_report.report(db, run, {"event": "fixed"})
    assert (outcome.state, outcome.result.get("code"), sent) == ("failed", HELD, [])


async def test_a_flow_post_is_held_but_its_gather_is_not(db, tmp_path, monkeypatch):
    run, _local, _root = await _run(db, tmp_path, "github")
    await _hold(db, run.project_id)
    ran = []

    async def handler(_db, _run, _params, node):
        ran.append(node.config["action"])
        return dispatch.ToolOutcome("succeeded"), "succeeded"

    for key in (catalog.CHANNEL_POST, catalog.SOURCE_LIST):
        monkeypatch.setitem(platform_actions.FLOW_ACTIONS, key, handler)
        node = SimpleNamespace(id="n", title="n", config={"action": key})
        outcome, route = await platform_actions._perform(db, run, node, key)
        assert (route, outcome.result.get("code")) == (
            ("failed", HELD) if key == catalog.CHANNEL_POST else ("succeeded", None))
    assert ran == [catalog.SOURCE_LIST]


async def test_the_servers_wip_push_is_held(db, tmp_path, monkeypatch):
    run, _local, _root = await _run(db, tmp_path, "github")
    run.context = {**run.context, "device_change": {"patch": "diff --git a/a b/a\n", "base": "a" * 40}}
    pushed = []

    async def push(*_args):
        pushed.append(True)
        return {"state": "pushed"}

    async def env(*_args):
        return None

    monkeypatch.setattr(server_wip, "build_and_push", push)
    monkeypatch.setattr("app.services.workflow_runs.workspace.origin_auth.origin_git_env", env)
    state = await _hold(db, run.project_id)
    held = await server_wip.push_from_device_change(db, run)
    assert (held["state"], held["reason"], pushed) == ("failed", HELD, [])
    await _lift(db, state)
    assert (await server_wip.push_from_device_change(db, run))["state"] == "pushed"


async def test_a_confirmed_publication_is_not_sent_and_stays_sendable(db):
    fake = FakeCloudV2()
    run, intent = await published_ready(db, fake)
    state = await _hold(db, run.project_id)
    held = await publish(db, run, fake)
    assert (held.ok, held.failure_class, fake.writes) == (False, dispatch.CLASS_PERMISSION, [])
    await _lift(db, state)
    await db.refresh(intent)
    assert (await publish(db, run, fake, entry=2)).ok and len(fake.writes) == 1


async def test_a_publication_that_may_have_been_sent_is_reconciled_during_the_stop(db, monkeypatch):
    fake = FakeCloudV2()
    run, _intent = await published_ready(db, fake)

    async def lost(*_args, **_kwargs):
        from app.services.workflow_runs.documentation.write_intent import mark_pending_reconcile

        await mark_pending_reconcile(db, _intent, reason="the reply was lost", error_class="transport")
        await db.commit()
        raise RuntimeError("worker lost")

    with monkeypatch.context() as patched:
        patched.setattr(publication_v2, "_prove_reply", lost)
        with pytest.raises(RuntimeError, match="worker lost"):
            await publish(db, run, fake)
    assert len(fake.writes) == 1
    await _hold(db, run.project_id)
    settled = await publish(db, run, fake, entry=2)
    assert settled.ok and len(fake.writes) == 1  # read back and adopted, never written again
