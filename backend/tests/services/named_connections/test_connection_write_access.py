"""The routing asks the caller's grant about the connection it chose, before any credential or execution."""

from __future__ import annotations

from types import SimpleNamespace

from app.services.named_connections.routes_model import (
    NAMED_CONNECTIONS_KEY,
    NamedConnectionRoutes,
    ResolvedNamedConnection,
)
from app.services.named_connections.tool_routing import routed_execute
from app.services.work_role_model.effective import UNRESTRICTED, HeldRole, WorkRoleGrant
from app.tool_contracts.connection_write_access import ConnectionWriteAccess, connection_write_refusal
from app.tools.context import ToolContext

JIRA = "https://jira.example.test"
OPS = ResolvedNamedConnection("id-ops", "jira", "ops", "workspace", frozenset({"OPS"}),
                              {"jira_url": JIRA, "jira_token": "fake-ops"})
ON_OPS = {"ticket_id": "OPS-1", "comment": "x"}


def _grant(*connection_ids: str) -> WorkRoleGrant:
    role = HeldRole(id="r", key="r", name="Engineer", trusted=False, delivery_connections="selected",
                    connection_ids=connection_ids, command_allow=(), command_deny=(), functions=(),
                    entries=("connector:*:write",))
    return WorkRoleGrant(workspace_id="ws", user_id="u", enforced=True, roles=(role,))


async def _call(tool: str, params: dict, grant: object) -> tuple[dict, list[str | None]]:
    ran: list[str | None] = []

    async def execute(_params: dict, context: ToolContext) -> dict:
        ran.append(context.connection_id)
        return {"ok": True}

    config = {"jira_url": JIRA, "jira_token": "fake-default", NAMED_CONNECTIONS_KEY: NamedConnectionRoutes((OPS,))}
    context = ToolContext(user_id="u", project_ids=["ws"], roles=[], session_id="s", project_config=config,
                          work_role_grant=grant)
    return await routed_execute(tool, params, context, execute), ran


def test_a_work_role_grant_is_the_contracts_implementation() -> None:
    assert isinstance(_grant(), ConnectionWriteAccess)


async def test_a_write_on_a_connection_outside_the_roles_is_refused_and_does_not_run() -> None:
    refused, ran = await _call("add_jira_comment", ON_OPS, _grant("id-other"))
    assert (refused["code"], refused["connection_id"]) == ("role_connection_not_granted", "id-ops")
    assert "'ops'" in refused["error"] and "Engineer" in refused["error"] and ran == []


async def test_a_granted_write_and_any_read_run_on_the_routed_connection() -> None:
    assert await _call("add_jira_comment", ON_OPS, _grant("id-ops")) == ({"ok": True}, ["id-ops"])
    assert await _call("get_jira_ticket", {"ticket_id": "OPS-1"}, _grant()) == ({"ok": True}, ["id-ops"])


async def test_without_a_narrowing_grant_the_write_runs() -> None:
    for grant in (None, UNRESTRICTED):
        assert await _call("add_jira_comment", ON_OPS, grant) == ({"ok": True}, ["id-ops"])
    assert connection_write_refusal(SimpleNamespace(), "add_jira_comment", "id-ops") is None
