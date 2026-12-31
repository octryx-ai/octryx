"""Publications a run sends without a governed tool call ask the requester policy again right before the send."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import delete, select, update

from app.models import Notification, Project, User, UserProject, UserRole, WorkflowRun, WorkflowRunEvent
from app.models.runtime.documentation_publication import INTENT_SENDABLE_STATES
from app.services.workflow_runs import failure, server_wip
from app.services.workflow_runs.bugs import report as bug_report
from app.services.workflow_runs.documentation import publication_v2
from app.services.workflow_runs.documentation.confluence_v2 import CloudV2Client
from app.services.workflow_runs.platform import deploy, jira, pr_work_state
from app.services.workflow_runs.platform.dispatch import CLASS_PERMISSION
from app.services.workflow_runs.sources import post as post_step
from app.services.workflow_runs.workspace import origin_auth
from app.tools import registry
from tests.flow_post_support import bound_target, teams_bot  # noqa: F401 - fixture
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.s1_publish_cloud_support import FakeCloudV2
from tests.s1_publish_run_support import publish, published_ready
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_run_moves_jira_item import WITH_REVIEW, _fake_jira, _jira_item
from tests.test_workflow_run_deploy_guard import Jenkins, approve, at_deploy
from tests.test_workflow_run_wip import PATCH_V2, _git, _repos

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
REVOKED = "requester_access_revoked"


async def _deactivate(db, run):
    await db.execute(update(User).where(User.id == run.requested_by).values(is_active=False)
                     .execution_options(synchronize_session=False))


async def _remove_member(db, run):
    await db.execute(delete(UserRole).where(UserRole.user_id == run.requested_by)
                     .execution_options(synchronize_session=False))
    await db.execute(delete(UserProject).where(UserProject.user_id == run.requested_by)
                     .execution_options(synchronize_session=False))


async def _close_workspace(db, run):
    await db.execute(update(Project).where(Project.id == run.project_id).values(is_active=False)
                     .execution_options(synchronize_session=False))


revocations = pytest.mark.parametrize("revoke", [_deactivate, _remove_member, _close_workspace])


async def _run(db, **fields) -> WorkflowRun:
    workspace = await seed_workspace(db)
    requester = await seed_member(db, workspace_id=workspace, role="member")
    run = WorkflowRun(**{"project_id": workspace, "workflow_kind": "phased", "workflow_key": "test", "title": "Totals",
                         "requested_by": requester, "status": "running", "current_node_id": "act",
                         "node_state": {"entry": 1}, "context": {}, **fields})
    db.add(run)
    await db.flush()
    return run


def _after(monkeypatch, owner, name, effect):
    original = getattr(owner, name)

    async def wrapped(*args, **kwargs):
        result = await original(*args, **kwargs)
        await effect()
        return result

    monkeypatch.setattr(owner, name, wrapped)


def _assert_refused(outcome, run):
    assert (outcome.ok, outcome.failure_class, outcome.result.get("code")) == (False, CLASS_PERMISSION, REVOKED)
    assert (run.status, run.node_state["pause"]["code"]) == ("paused", REVOKED)


async def _post_run(db):
    run = await _run(db, context={"composed": {"write": {"brief": "Two tickets are open."}}})
    project = await db.get(Project, run.project_id)
    project.config = {**dict(project.config or {}), "data_policy": {"classification": "internal"}}
    return run, {"target": await bound_target(db, run.project_id, run.requested_by)}


@revocations
async def test_a_channel_post_is_not_sent_when_access_ends_while_it_is_composed(
    db, teams_bot, monkeypatch, revoke,  # noqa: F811
):
    run, params = await _post_run(db)
    _after(monkeypatch, post_step, "_message", lambda: revoke(db, run))
    outcome, route = await post_step.post(db, run, params, None)
    assert (route, teams_bot.sent, run.context.get("posted")) == ("failed", [], None)
    _assert_refused(outcome, run)


async def test_a_channel_post_is_sent_while_access_holds(db, teams_bot):  # noqa: F811
    run, params = await _post_run(db)
    outcome, _route = await post_step.post(db, run, params, None)
    assert outcome.ok and len(teams_bot.sent) == 1


@revocations
async def test_an_approved_deploy_is_not_triggered_after_revocation(db, monkeypatch, revoke):
    jenkins, workspace = Jenkins(), await seed_workspace(db)
    (await db.get(Project, workspace)).config = {"deploy_job": "deploy-prod"}
    run = await at_deploy(db, workspace)
    run.status, run.waiting_kind = "running", None
    await approve(db, run)

    async def client(_db, _run):
        await revoke(db, run)
        return jenkins

    monkeypatch.setattr(deploy, "jenkins_client", client)
    outcome = await deploy.run_deploy(db, run, {})
    assert jenkins.triggered == []
    _assert_refused(outcome, run)


@revocations
async def test_a_confirmed_page_is_not_written_and_stays_sendable(db, monkeypatch, revoke):
    fake = FakeCloudV2()
    run, intent = await published_ready(db, fake)
    requester = run.requested_by
    with monkeypatch.context() as patch:
        _after(patch, publication_v2, "_presend_problems", lambda: revoke(db, run))
        refused = await publish(db, run, fake)
    assert (fake.writes, fake.labels) == ([], [])
    _assert_refused(refused, run)
    await db.refresh(intent)
    assert intent.state in INTENT_SENDABLE_STATES
    if revoke is _deactivate:
        await db.execute(update(User).where(User.id == requester).values(is_active=True))
        run.status, run.pause_reason = "running", None
        assert (await publish(db, run, fake, entry=2)).ok and len(fake.writes) == 1


@revocations
async def test_a_written_page_gets_no_label_after_revocation(db, monkeypatch, revoke):
    fake = FakeCloudV2()
    run, _intent = await published_ready(db, fake)
    _after(monkeypatch, CloudV2Client, "create_page", lambda: revoke(db, run))
    await publish(db, run, fake)
    assert (len(fake.writes), fake.labels) == (1, [])


async def _change(db, tmp_path, monkeypatch):
    async def no_credential(*_args):
        return None

    monkeypatch.setattr(origin_auth, "origin_git_env", no_credential)
    remote, server, base = _repos(tmp_path, monkeypatch)
    run = await _run(db, context={"local_path": str(server), "base_sha": base,
                                  "device_change": {"base": base, "patch": PATCH_V2}})
    await db.commit()
    return remote, run


@revocations
@pytest.mark.parametrize("release", [True, False])
async def test_work_in_progress_is_not_pushed_when_access_ends_during_the_remote_reads(
    db, tmp_path, monkeypatch, revoke, release,
):
    remote, run = await _change(db, tmp_path, monkeypatch)
    _after(monkeypatch, server_wip, "_remote_tip", lambda: revoke(db, run))
    result = await server_wip.push_from_device_change(db, run, release=release)
    assert (result["state"], result["reason"]) == ("failed", REVOKED)
    assert "octryx-wip" not in _git(remote, "branch", "--list", "octryx-wip/*")


@revocations
async def test_a_revoked_requester_reaches_no_remote_at_all(db, tmp_path, monkeypatch, revoke):
    _remote, run = await _change(db, tmp_path, monkeypatch)
    calls = []

    async def remote_git(_root, *args, **_kwargs):
        calls.append(args)
        return 1, "", ""

    monkeypatch.setattr(server_wip, "remote_git", remote_git)
    await revoke(db, run)
    assert (await server_wip.push_from_device_change(db, run))["reason"] == REVOKED and calls == []


async def test_the_push_asks_for_the_requester_the_run_has_now(db, tmp_path, monkeypatch):
    remote, run = await _change(db, tmp_path, monkeypatch)
    former = SimpleNamespace(requested_by=run.requested_by, project_id=run.project_id)
    successor = await seed_member(db, workspace_id=run.project_id, role="member")

    async def hand_over():
        await db.execute(update(WorkflowRun).where(WorkflowRun.id == run.id).values(requested_by=successor)
                         .execution_options(synchronize_session=False))
        await _deactivate(db, former)

    _after(monkeypatch, server_wip, "_remote_tip", hand_over)
    assert (await server_wip.push_from_device_change(db, run, release=True))["state"] == "pushed"
    assert "octryx-wip" in _git(remote, "branch", "--list", "octryx-wip/*")


async def _tracked(db, monkeypatch, **fields):
    calls = _fake_jira(monkeypatch, WITH_REVIEW)
    run = await _run(db)
    item = await _jira_item(db, project_id=run.project_id, **fields)
    run.work_item_id, run.ticket_key = item.id, item.source_key
    await db.flush()
    return run, item, calls


async def test_a_tracker_move_is_written_while_access_holds(db, monkeypatch):
    run, item, calls = await _tracked(db, monkeypatch)
    user = await db.get(User, run.requested_by)
    assert (await pr_work_state.move_item(db, run, item, user, "review", "PR open"))["status"] == "applied"
    assert [method for method, _path, _body in calls] == ["GET", "POST"]


@revocations
async def test_a_tracker_move_after_the_pull_request_is_not_written(db, monkeypatch, revoke):
    run, item, calls = await _tracked(db, monkeypatch)
    user = await db.get(User, run.requested_by)
    await revoke(db, run)
    result = await pr_work_state.move_item(db, run, item, user, "review", "PR open")
    assert (result["status"], result["reason"], item.work_state, calls) == ("skipped", REVOKED, "intake", [])


@pytest.fixture
def moves(monkeypatch):
    from app.services.secure_work import lifecycle_transitions

    made = []

    async def move(_db, *, to_state, **_kwargs):
        made.append(to_state)
        return {"status": "applied"}

    monkeypatch.setattr(lifecycle_transitions, "auto_transition_work_item", move)
    return made


@revocations
async def test_the_transition_step_is_refused(db, monkeypatch, moves, revoke):
    run, _item, _calls = await _tracked(db, monkeypatch)
    assert (await jira.transition(db, run, {"work_state": "review"})).ok and moves == ["review"]
    await revoke(db, run)
    _assert_refused(await jira.transition(db, run, {"work_state": "done"}), run)
    assert moves == ["review"]


@revocations
async def test_the_outcome_of_a_run_moves_no_tracker(db, monkeypatch, moves, revoke):
    run, _item, _calls = await _tracked(db, monkeypatch)
    await revoke(db, run)
    await failure.outcome_work_state(db, run, outcome="blocked", config={})
    detail = await db.scalar(select(WorkflowRunEvent.detail).where(WorkflowRunEvent.run_id == run.id))
    assert (moves, detail["result"], detail["reason"]) == ([], "skipped", REVOKED)


@revocations
async def test_a_bug_report_stops_before_its_comment_and_its_move(db, monkeypatch, moves, revoke):
    calls = []

    async def execute(name, _arguments, _context):
        calls.append(name)
        return {"comment_id": "1"}

    monkeypatch.setattr(registry, "execute_tool_with_plugins", execute)
    run, _item, _calls = await _tracked(db, monkeypatch, issue_type="bug")
    await revoke(db, run)
    _assert_refused(await bug_report.report(db, run, {"event": "fixed"}), run)
    assert (calls, moves) == ([], [])


@revocations
async def test_a_bug_report_moves_nothing_when_access_ends_during_its_comment(db, monkeypatch, moves, revoke):
    run, _item, _calls = await _tracked(db, monkeypatch, issue_type="bug")

    async def commented(*_args):
        await revoke(db, run)
        return "commented"

    monkeypatch.setattr(bug_report, "_ticket_comment", commented)
    _assert_refused(await bug_report.report(db, run, {"event": "released"}), run)
    assert moves == [] and await db.scalar(select(Notification.id).where(
        Notification.user_id == run.requested_by)) is None
