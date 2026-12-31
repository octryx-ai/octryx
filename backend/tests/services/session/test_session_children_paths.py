from __future__ import annotations

import ast
import posixpath
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import DeviceJob, Session
from app.services.agent_gateway.policy import load_workspace_policy
from app.services.devices.run_trace import GATEWAY_JOB_KEY
from app.services.gateway_actions.child_path_scope import RESOLVED_PATH_KEY
from app.services.gateway_actions.tool_decision import decide_tool_check
from app.services.gateway_contract.agent import EXTERNAL_AGENT_TYPE
from app.services.session.children.prompts import child_prompt
from app.services.session.children.slots import children_of
from app.services.session.children.spawn import start_children
from app.services.session.children.tasks import ChildTask, TaskError, parse_tasks
from app.services.session_contracts.child_limits import CHILD_TASK_KEY
from tests.devices.test_agent_runtime_pool import _runner
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - the server runners are on

SCOPE = ("src/orders/*", "docs/orders.md")


class Child:
    def __init__(self, db, gateway, job, policy):
        self.db, self.gateway, self.job, self.policy = db, gateway, job, policy

    async def check(self, tool: str, mode: str = "acceptEdits", cwd: str = "", **tool_input) -> dict:
        cwd = cwd or self.job.folder
        resolved = tool_input.pop("resolved", _launcher_resolves(tool_input, cwd, self.job.folder))
        hook_input = {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": cwd,
                      "permission_mode": mode, "tool_input": tool_input,
                      **({RESOLVED_PATH_KEY: resolved} if resolved else {})}
        return await decide_tool_check(self.db, session=self.gateway, session_key="k", policy=self.policy,
                                       hook_input=hook_input)


def _launcher_resolves(tool_input: dict, cwd: str, folder: str) -> str | None:
    # What the launcher reports for a file write without symlinks: the path relative to the work folder.
    raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    if not raw:
        return None
    path = posixpath.normpath(raw if raw.startswith("/") else posixpath.join(cwd, raw))
    relative = posixpath.relpath(path, folder)
    return ".." if relative.startswith("..") else relative


async def _child(client, db, auth_user, paths=SCOPE, project=None) -> Child:
    if project is None:
        _runner_device, project = await _runner(client, db)
    parent = Session(user_id=auth_user.id, project_id=project.id, agent_type="diagnosis", origin="device_chat",
                     metadata_={})
    db.add(parent)
    await db.commit()
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=[ChildTask("Fix", "p", paths=paths)])
    await db.commit()
    (child,) = await children_of(db, parent.id)
    job = (await db.execute(select(DeviceJob).where(DeviceJob.session_id == child.id))).scalar_one()
    gateway = Session(user_id=auth_user.id, project_id=project.id, agent_type=EXTERNAL_AGENT_TYPE,
                      origin="model_gateway", metadata_={GATEWAY_JOB_KEY: job.id})
    db.add(gateway)
    await db.commit()
    found = Child(db, gateway, job, (await load_workspace_policy(db, project.id)).policy)
    found.project = project
    return found


def _reason(answer: dict) -> str:
    return answer["reason"] if answer["decision"] == "deny" else "allowed"


@pytest.mark.asyncio
async def test_a_scoped_child_writes_only_inside_its_paths(client, db, auth_user):
    child = await _child(client, db, auth_user)
    folder = child.job.folder

    inside = await child.check("Edit", file_path=f"{folder}/src/orders/api.py", old_string="a", new_string="b")
    named = await child.check("Write", file_path="docs/orders.md", content="x")
    outside = await child.check("Write", file_path=f"{folder}/src/billing/api.py", content="x")
    escaped = await child.check("Edit", file_path=f"{folder}/src/orders/link.py", resolved="src/billing/api.py",
                                old_string="a", new_string="b")
    above = await child.check("Write", file_path=f"{folder}/../other/x.py", content="x")
    patch = await child.check("Write", file_path=f"{folder}/README.md", codex_patch=True)

    assert [_reason(answer) for answer in (inside, named)] == ["allowed", "allowed"]
    assert [_reason(answer) for answer in (outside, escaped, above, patch)] == ["child_path_outside"] * 4
    assert "src/orders/*, docs/orders.md" in outside["message"] and "'src/billing/api.py'" in outside["message"]


@pytest.mark.asyncio
async def test_a_scoped_childs_shell_reads_and_runs_tests_only(client, db, auth_user):
    child = await _child(client, db, auth_user)

    answers = {command: _reason(await child.check("Bash", command=command)) for command in (
        "git status", "cat src/orders/api.py | wc -l", "pytest tests/test_orders.py",
        "touch src/orders/new.py", "echo x > src/orders/api.py", "sh -c 'rm -rf src'")}

    assert answers == {"git status": "allowed", "cat src/orders/api.py | wc -l": "allowed",
                       "pytest tests/test_orders.py": "allowed", "touch src/orders/new.py": "child_shell_scoped",
                       "echo x > src/orders/api.py": "child_shell_scoped", "sh -c 'rm -rf src'": "child_shell_scoped"}


@pytest.mark.asyncio
async def test_the_scope_holds_in_bypass_mode_and_an_unscoped_child_has_none(client, db, auth_user):
    scoped = await _child(client, db, auth_user)
    free = await _child(client, db, auth_user, paths=(), project=scoped.project)

    bypassed = await scoped.check("Write", "bypassPermissions", file_path=f"{scoped.job.folder}/x.py", content="x")
    unscoped = await free.check("Write", file_path=f"{free.job.folder}/x.py", content="x")
    shell = await free.check("Bash", command="touch x.py")

    assert _reason(bypassed) == "child_path_outside"
    assert not {_reason(unscoped), _reason(shell)} & {"child_path_outside", "child_shell_scoped"}


@pytest.mark.asyncio
async def test_the_scope_is_kept_on_the_child_and_named_in_its_prompt(client, db, auth_user):
    child = await _child(client, db, auth_user)
    task = (await db.get(Session, child.job.session_id)).metadata_[CHILD_TASK_KEY]

    assert task["paths"] == list(SCOPE)
    assert "You may change only files matching: src/orders/*, docs/orders.md." in child_prompt(task)


@pytest.mark.parametrize(("paths", "reason"), [
    ([], "paths_invalid"), ("src/*", "paths_invalid"), (["src/orders/"], "paths_invalid"), (["/etc/*"], "paths_invalid"), (["../x"], "paths_invalid"),
    (["src/../x"], "paths_invalid"), ([""], "paths_invalid"), ([3], "paths_invalid"), (["x"] * 21, "paths_invalid"),
])
def test_task_paths_are_checked(paths, reason):
    with pytest.raises(TaskError) as refused:
        parse_tasks([{"title": "t", "prompt": "p", "paths": paths}])
    assert refused.value.reason == reason


def test_paths_and_read_only_do_not_go_together_and_valid_paths_are_kept():
    with pytest.raises(TaskError) as refused:
        parse_tasks([{"title": "t", "prompt": "p", "paths": ["src/*"], "read_only": True}])
    (task,) = parse_tasks([{"title": "t", "prompt": "p", "paths": ["./src/*", "src/*", "docs/a.md"]}])

    assert refused.value.reason == "paths_with_read_only"
    assert task.paths == ("src/*", "docs/a.md")


@pytest.mark.asyncio
async def test_a_scoped_child_may_use_only_reads_platform_tools_file_writes_and_its_shell(client, db, auth_user):
    child = await _child(client, db, auth_user)

    answers = {name: _reason(await child.check(name, **tool_input)) for name, tool_input in (
        ("Read", {"file_path": f"{child.job.folder}/src/billing/api.py"}),
        ("mcp__octryx-knowledge__knowledge_search", {"query": "orders"}),
        ("Monitor", {"command": "git status"}),
        ("mcp__github__create_or_update_file", {"path": "src/billing/api.py", "content": "x"}),
        ("NewWriteTool", {"target": "src/billing/api.py"}))}
    monitor = _reason(await child.check("Monitor", command="rm -rf src"))

    assert answers == {"Read": "allowed", "mcp__octryx-knowledge__knowledge_search": "allowed", "Monitor": "allowed",
                       "mcp__github__create_or_update_file": "child_tool_scoped", "NewWriteTool": "child_tool_scoped"}
    assert monitor == "child_shell_scoped"


@pytest.mark.asyncio
async def test_a_scoped_write_needs_the_launchers_resolved_path_and_survives_a_cd(client, db, auth_user):
    child = await _child(client, db, auth_user)
    folder = child.job.folder

    unresolved = await child.check("Write", file_path=f"{folder}/src/orders/new.py", content="x", resolved=None)
    after_cd = await child.check("Edit", cwd=f"{folder}/src", file_path="orders/api.py", old_string="a",
                                 new_string="b")

    assert _reason(unresolved) == "child_path_outside"
    assert _reason(after_cd) == "allowed"


def test_the_platforms_shell_like_tools_are_the_launchers():
    from app.services.agent_gateway.tool_check import SHELL_TOOL_NAMES

    source = Path(__file__).resolve().parents[4] / "clients/octryx-claude/octryx_claude/shell_tools.py"
    tree = ast.parse(source.read_text())
    (launcher,) = [ast.literal_eval(node.value.args[0]) for node in ast.walk(tree) if isinstance(node, ast.Assign)
                   and getattr(node.targets[0], "id", "") == "SHELL_TOOL_NAMES"]
    assert launcher <= SHELL_TOOL_NAMES


@pytest.mark.asyncio
async def test_plan_turns_and_restricted_children_get_the_restricted_offer(client, db, auth_user):
    from app.services.devices.job_offer import offer_body
    from app.services.session_contracts.child_shell import restricts_shell

    scoped = await _child(client, db, auth_user)
    free = await _child(client, db, auth_user, paths=(), project=scoped.project)
    restricted = await restricts_shell(db, scoped.job)
    unrestricted = await restricts_shell(db, free.job)
    free.job.turn_permission_mode = "plan"

    assert (restricted, unrestricted, await restricts_shell(db, free.job)) == (True, False, True)
    assert offer_body(scoped.job, limits={}, restricted=True)["restricted"] is True
    assert "restricted" not in offer_body(scoped.job, limits={})


@pytest.mark.asyncio
async def test_a_run_a_scoped_child_joins_narrows_its_paths_never_replaces_them(client, db, auth_user, monkeypatch):
    from app.services.workflow_runs.octryx import hooks

    async def the_run_allows_all(db, **_kwargs):
        return None, {"phase": "Free"}

    monkeypatch.setattr(hooks, "run_pre_tool_use", the_run_allows_all)
    child = await _child(client, db, auth_user)

    outside = await child.check("Write", file_path=f"{child.job.folder}/src/billing/api.py", content="x")
    inside = await child.check("Write", file_path=f"{child.job.folder}/src/orders/new.py", content="x")

    assert _reason(outside) == "child_path_outside" and _reason(inside) == "allowed"


@pytest.mark.asyncio
async def test_a_restricted_job_is_never_offered_local_tool_decisions(client, db, auth_user, monkeypatch):
    from app.services.devices.jobs_channel import _thread_run
    from app.services.workflow_runs.octryx import local_decisions

    async def phase_decides_locally(*_args, **_kwargs):
        return {"tools": "local"}

    monkeypatch.setattr(local_decisions, "local_decisions_offer", phase_decides_locally)
    scoped = await _child(client, db, auth_user)
    free = await _child(client, db, auth_user, paths=(), project=scoped.project)

    assert (await _thread_run(db, scoped.job))["local_decisions"] is None
    assert (await _thread_run(db, free.job))["local_decisions"] == {"tools": "local"}
