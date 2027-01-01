"""A change over the pull request size limit gets no pull request: the run pauses to split it or for a Workspace
admin to open it anyway; the limit is the workflow's, a Workspace overrides it, and planning phases are told."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.models import User, WorkflowRunEvent
from app.services.device_contracts.device_runs_keys import DeviceRunsPolicyError, normalize_device_runs
from app.services.devices.workspace_policy import set_workspace_device_runs
from app.services.flow_definitions import validate_flow_definition
from app.services.workflow_runs import pr_size
from app.services.workflow_runs.actions import available_actions, perform_action
from app.services.workflow_runs.octryx.phase_brief import phase_brief
from app.services.workflow_runs.platform import repo_ref, scm
from app.services.workflow_runs.records import WorkflowRunError
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_platform_actions import FakeTools, _item, _run

pytestmark = pytest.mark.usefixtures("scripted_pool")
SEEDS = Path(pr_size.__file__).with_name("seeds") / "phased_workflows.json"
PUSH = repo_ref.TOOLS["github"]["push"]
PR = repo_ref.TOOLS["github"]["pr"]


def _chain(limit: int | None) -> dict:
    nodes = [{"id": "start", "type": "start"},
             {"id": "branch", "type": "platform_action", "config": {"action": "scm.create_branch",
                                                                    "params": {"branch_type": "feature"}}},
             {"id": "push", "type": "platform_action", "config": {"action": "scm.push"}},
             {"id": "pr", "type": "platform_action", "config": {"action": "scm.open_pr"}},
             {"id": "action_failed", "type": "pause", "config": {"reason": "action_failed"}},
             {"id": "ok", "type": "outcome", "config": {"outcome": "delivered"}},
             {"id": "ko", "type": "outcome", "config": {"outcome": "blocked"}}]
    edges = [{"id": "1", "source_node_id": "start", "target_node_id": "branch"},
             {"id": "2", "source_node_id": "branch", "target_node_id": "push", "when": "succeeded"},
             {"id": "3", "source_node_id": "branch", "target_node_id": "ko", "when": "failed"},
             {"id": "4", "source_node_id": "push", "target_node_id": "pr", "when": "succeeded"},
             {"id": "5", "source_node_id": "push", "target_node_id": "ko", "when": "failed"},
             {"id": "6", "source_node_id": "pr", "target_node_id": "ok", "when": "succeeded"},
             {"id": "7", "source_node_id": "pr", "target_node_id": "action_failed", "when": "failed"},
             {"id": "8", "source_node_id": "action_failed", "target_node_id": "ko"}]
    return {"execution_kind": "phased", "nodes": nodes, "edges": edges,
            **({"pr_size_limit_lines": limit} if limit is not None else {})}


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={"GIT_CONFIG_NOSYSTEM": "1", "HOME": str(cwd), "PATH": "/usr/bin:/bin:/usr/local/bin",
                               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                               "GIT_COMMITTER_EMAIL": "t@t"}).stdout.strip()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "work"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("payments\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


def _commit_change(repo: Path, lines: int) -> str:
    (repo / "totals.py").write_text("".join(f"value_{index} = {index}\n" for index in range(lines)))
    (repo / "uv.lock").write_text("".join(f"pin {index}\n" for index in range(500)))  # never counted
    (repo / "logo.png").write_bytes(bytes(range(256)) * 4)  # binary: never counted
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "change")
    return _git(repo, "rev-parse", "HEAD")


# The push commits the agent's change first, as the device's work would be on the branch.
class AgentWork(FakeTools):
    def __init__(self, monkeypatch, repo: Path, lines: int):
        super().__init__(monkeypatch, {repo_ref.TOOLS["github"]["prepare"]: [{"local_path": str(repo)}],
                                       PR: [{"number": 21, "html_url": "https://scm.test/pr/21", "status": "created",
                                             "reviewers_unresolved": []}]})
        fake = scm.dispatch_tool

        async def dispatch(db, run, tool, arguments, **kwargs):
            if tool == PUSH:
                self.answers[PUSH] = [{"status": "pushed", "head_commit": _commit_change(repo, lines)}]
            return await fake(db, run, tool, arguments, **kwargs)

        monkeypatch.setattr(scm, "dispatch_tool", dispatch)


def test_the_workspace_overrides_the_workflow_and_zero_switches_it_off():
    assert pr_size.effective_limit(800, None) == 800
    assert pr_size.effective_limit(800, {"pr_size_limit_lines": None}) == 800
    assert pr_size.effective_limit(800, {"pr_size_limit_lines": 1500}) == 1500
    assert pr_size.effective_limit(800, {"pr_size_limit_lines": 0}) == 0
    assert pr_size.effective_limit(None, {}) == 0  # a workflow without a limit has none
    assert pr_size.effective_limit("800", {"pr_size_limit_lines": "9"}) == 0


def test_the_workspace_setting_is_null_zero_or_a_bounded_whole_number():
    for value in (None, 0, 800, pr_size.MAX_LIMIT):
        assert normalize_device_runs({"pr_size_limit_lines": value}, "p") == {"pr_size_limit_lines": value}
    for value in (-1, "800", 8.5, pr_size.MAX_LIMIT + 1, True):
        with pytest.raises(DeviceRunsPolicyError):
            normalize_device_runs({"pr_size_limit_lines": value}, "p")


def test_the_limit_lives_in_the_workflow_definition_and_is_validated():
    seeds = {item["key"]: item["definition"] for item in json.loads(SEEDS.read_text(encoding="utf-8"))}
    assert {key: seeds[key].get("pr_size_limit_lines") for key in ("team-delivery", "epic-delivery", "spec-writing")} \
        == {"team-delivery": 800, "epic-delivery": 800, "spec-writing": 800}
    assert validate_flow_definition(seeds["team-delivery"])["valid"]
    assert validate_flow_definition(_chain(50))["valid"]
    codes = [error["code"] for error in validate_flow_definition(_chain(-3))["errors"]]
    assert "pr_size_limit_lines" in codes


def test_a_planning_phase_is_told_the_limit_and_a_building_phase_is_not():
    run = SimpleNamespace(limits={"pr_size_limit_lines": 800})
    base = {"title": "Plan", "node_id": "plan", "capability_class": "change", "checks": [], "path_rules": {},
            "protected_files": [], "how_to_run_tests": "x"}
    for output in ("work_plan", "story_plan"):
        brief = phase_brief(run, {"phase": {**base, "output": output}})
        assert "at most 800 changed lines" in brief and "split larger work into smaller stories" in brief
    assert "changed lines" not in phase_brief(run, {"phase": {**base, "output": "reproduction"}})
    assert "changed lines" not in phase_brief(SimpleNamespace(limits={}), {"phase": {**base, "output": "work_plan"}})


@pytest.mark.asyncio
async def test_lockfiles_and_binary_files_do_not_count(tmp_path):
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit_change(repo, 12)
    assert await pr_size.changed_lines(str(repo), base, head) == (12, 1)


@pytest.mark.asyncio
async def test_over_the_limit_the_run_pauses_without_a_pull_request_and_an_admin_opens_it_anyway(
        db, monkeypatch, tmp_path):
    repo = _repo(tmp_path)
    tools = AgentWork(monkeypatch, repo, lines=12)
    item = await _item(db)
    run = await _run(db, _chain(10), work_item_id=item.id, repository="github:acme/payments")
    assert (run.status, run.pause_reason) == ("paused", "pr_too_large"), run.context
    assert PR not in tools.tools()
    assert run.context["pr_size"]["lines"] == 12 and run.context["pr_size"]["limit"] == 10
    assert "too large to review: 12 lines changed in 1 files, the limit is 10" in run.node_state["pause"]["message"]
    assert "12 lines changed, the limit is 10" in run.context["change_plan_reason"]["reason"]
    admin = await admin_user(db)
    keys = [action["key"] for action in await available_actions(db, run, access="write", user=admin)]
    assert keys[:2] == ["change_plan", "open_pr_anyway"] and "retry_action" not in keys and "abort" in keys

    with pytest.raises(WorkflowRunError):  # retrying cannot make the change smaller
        await perform_action(db, run, user=admin, body={"action": "continue"})
    with pytest.raises(WorkflowRunError) as missing:
        await perform_action(db, run, user=admin, body={"action": "open_pr_anyway", "reason": "  "})
    assert missing.value.code == "reason_required"

    await perform_action(db, run, user=admin, body={"action": "open_pr_anyway", "reason": "generated migration"})
    assert run.outcome == "delivered" and PR in tools.tools()
    override = run.context["pr_size_override"]
    assert (override["lines"], override["limit"], override["by"], override["reason"]) == (
        12, 10, admin.id, "generated migration")
    assert "change_plan_reason" not in run.context
    events = (await db.execute(WorkflowRunEvent.__table__.select().where(
        WorkflowRunEvent.run_id == run.id, WorkflowRunEvent.kind == pr_size.EVENT_OPENED_ANYWAY))).all()
    assert len(events) == 1


@pytest.mark.asyncio
async def test_only_a_workspace_admin_opens_it_anyway(db, monkeypatch, tmp_path):
    from tests.knowledge_evidence_seed_support import seed_member

    repo = _repo(tmp_path)
    AgentWork(monkeypatch, repo, lines=12)
    item = await _item(db)
    run = await _run(db, _chain(10), work_item_id=item.id, repository="github:acme/payments")
    member = await db.get(User, await seed_member(db, workspace_id=run.project_id, role="member"))
    with pytest.raises(WorkflowRunError) as refused:
        await pr_size.open_anyway(db, run, user=member, reason="please", pause=dict(run.node_state["pause"]))
    assert refused.value.code == "workspace_admin_only" and "pr_size_override" not in run.context


@pytest.mark.asyncio
async def test_within_the_limit_or_switched_off_by_the_workspace_the_pull_request_opens(db, monkeypatch, tmp_path):
    from tests.agent_definition_revision_fixtures import make_project

    within = AgentWork(monkeypatch, _repo(tmp_path / "a"), lines=12)
    run = await _run(db, _chain(20), work_item_id=(await _item(db)).id, repository="github:acme/payments")
    assert run.outcome == "delivered" and PR in within.tools()

    project = await make_project(db)
    admin = await admin_user(db)
    await set_workspace_device_runs(db, project=project, patch={"pr_size_limit_lines": 0}, actor_id=admin.id)
    off = AgentWork(monkeypatch, _repo(tmp_path / "b"), lines=12)
    run = await _run(db, _chain(10), work_item_id=(await _item(db, project_id=project.id)).id,
                     project_id=project.id, repository="github:acme/payments")
    assert run.limits["pr_size_limit_lines"] == 0 and run.outcome == "delivered" and PR in off.tools()


def test_changing_the_plan_tells_the_planner_why():
    reason = pr_size.change_plan_reason({"lines": 1400, "limit": 800})
    assert reason["intent"] == "split the work into smaller stories"
    assert "1400 lines changed, the limit is 800" in reason["reason"]
