"""A write on the Workspace's one connection asks the grant too, and a broken grant is never taken for an absent one."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.services.named_connections.route_planner import plan_route
from app.services.named_connections.tool_routing import routed_execute
from app.services.work_role_model.effective import UNRESTRICTED, HeldRole, WorkRoleGrant
from app.services.work_role_model.surfaces import dispatch_refusal, trusted_writes, write_connection_refusal
from app.tool_contracts.connection_write_access import CODE_GRANT_INVALID
from app.tool_contracts.context import ToolContext
from app.tools.registry import TOOL_REGISTRY, execute_tool

WRITE, READ, OTHER_WRITE = "add_jira_comment", "get_jira_ticket", "write_workspace_file"
CONFIG = {"jira_url": "https://jira.example.test", "jira_token": "fake-default"}
PARAMS = {WRITE: {"ticket_id": "OPS-1", "comment": "x"}, READ: {"ticket_id": "OPS-1"},
          OTHER_WRITE: {"path": "a.txt", "content": "x"}}
BROKEN = [pytest.param(object(), id="object"), pytest.param({"enforced": True}, id="dict"),
          pytest.param(False, id="false"), pytest.param(WorkRoleGrant, id="class")]


def _grant(delivery: str, *connection_ids: str, platform_admin: bool = False) -> WorkRoleGrant:
    role = HeldRole(id="r", key="r", name="Engineer", trusted=False, delivery_connections=delivery,
                    connection_ids=connection_ids, command_allow=(), command_deny=(), functions=(),
                    entries=("risk:read", "connector:*:write"))
    return WorkRoleGrant(workspace_id="ws", user_id="u", enforced=True, platform_admin=platform_admin, roles=(role,))


def _context(grant: object, **extra: Any) -> ToolContext:
    return ToolContext(user_id="u", project_ids=["ws"], roles=[], session_id="s", project_config=dict(CONFIG),
                       work_role_grant=grant, **extra)


async def _run(tool_name: str, grant: object, **extra: Any) -> tuple[Any, int]:
    ran: list[dict] = []

    async def execute(params: dict, _context: ToolContext) -> dict:
        ran.append(params)
        return {"ok": True}

    return await routed_execute(tool_name, PARAMS[tool_name], _context(grant, **extra), execute), len(ran)


def test_the_calls_take_the_unrouted_path() -> None:
    plans = {name: plan_route(name, PARAMS[name], CONFIG) for name in PARAMS}
    assert all(plan.passthrough for plan in plans.values())
    assert plans[WRITE].descriptor is not None and plans[READ].descriptor is not None
    assert plans[OTHER_WRITE].descriptor is None


@pytest.mark.parametrize("workflow", [False, True])
@pytest.mark.parametrize("connection_ids", [(), ("id-other",), ("default",)])
async def test_a_role_of_selected_connections_does_not_write_on_the_default(
    connection_ids: tuple[str, ...], workflow: bool
) -> None:
    refused, ran = await _run(WRITE, _grant("selected", *connection_ids), workflow_platform_action=workflow)
    assert (refused["code"], refused["connection_id"], ran) == ("role_connection_not_granted", None, 0)
    assert "'default'" in refused["error"]


@pytest.mark.parametrize("grant", BROKEN)
async def test_a_broken_grant_does_not_write_on_the_default(grant: object) -> None:
    refused, ran = await _run(WRITE, grant)
    assert (refused["code"], ran) == (CODE_GRANT_INVALID, 0)


@pytest.mark.parametrize("grant", [None, UNRESTRICTED, _grant("all"), _grant("selected", platform_admin=True)],
                         ids=["none", "switch-off", "all-connections", "platform-admin"])
async def test_a_permitted_write_runs_on_the_default(grant: object) -> None:
    assert await _run(WRITE, grant) == ({"ok": True}, 1)


async def test_reads_and_tools_without_a_connection_are_unchanged() -> None:
    assert await _run(READ, _grant("selected")) == ({"ok": True}, 1)
    assert await _run(OTHER_WRITE, _grant("selected")) == ({"ok": True}, 1)


@pytest.mark.parametrize("grant", BROKEN)
@pytest.mark.parametrize("tool_name", [WRITE, READ, OTHER_WRITE])
def test_the_dispatch_refuses_every_tool_under_a_broken_grant(grant: object, tool_name: str) -> None:
    refused = dispatch_refusal(tool_name, SimpleNamespace(work_role_grant=grant))
    assert refused is not None
    assert (refused["code"], refused["state"], refused["policy"]) == (CODE_GRANT_INVALID, "denied", "work_role")


def test_the_dispatch_keeps_absent_and_valid_grants() -> None:
    assert dispatch_refusal(WRITE, SimpleNamespace()) is None
    for grant in (None, UNRESTRICTED, _grant("all"), _grant("selected")):
        assert dispatch_refusal(WRITE, SimpleNamespace(work_role_grant=grant)) is None
    refused = dispatch_refusal(OTHER_WRITE, SimpleNamespace(work_role_grant=_grant("all")))
    assert refused is not None and refused["code"] == "role_tool_not_granted"


@pytest.mark.parametrize("grant", BROKEN)
def test_the_service_check_refuses_a_broken_grant_and_never_trusts_it(grant: object) -> None:
    context = SimpleNamespace(work_role_grant=grant)
    refused = write_connection_refusal(WRITE, context, "id-ops", "ops")
    assert refused is not None and refused["code"] == CODE_GRANT_INVALID
    assert trusted_writes(context) is False


async def test_the_registry_refuses_a_broken_grant_before_the_tool_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[dict] = []

    async def execute(params: dict, _context: ToolContext) -> dict:
        ran.append(params)
        return {"ok": True}

    monkeypatch.setattr(TOOL_REGISTRY[READ], "execute", execute)
    refused = await execute_tool(READ, PARAMS[READ], _context(object()))
    assert refused["code"] == CODE_GRANT_INVALID and ran == []


@pytest.mark.parametrize("tool", ["trigger_workflow", "retry_job", "cancel_pipeline", "get_job_logs"])
@pytest.mark.parametrize("params", [{}, {"provider": "azure_devops"}])
async def test_shared_tools_check_the_connection_even_when_the_provider_is_resolved_later(tool, params):
    from unittest.mock import AsyncMock

    context = _context(_grant("selected", "named"))
    context.project_config = {"github_url": "https://scm.example.test"}
    plan = plan_route(tool, params, context.project_config)
    assert plan.passthrough and plan.descriptor is None
    execute = AsyncMock(return_value={"ok": True})
    result = await routed_execute(tool, params, context, execute)
    if tool == "get_job_logs":
        execute.assert_awaited_once()
        assert result == {"ok": True}
    else:
        execute.assert_not_awaited()
        assert result["code"] == "role_connection_not_granted"
