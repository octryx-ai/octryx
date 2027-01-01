"""A grant that is present but unusable refuses the write; only an absent grant means nothing narrows the call."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.services.named_connections.routes_model import (
    NAMED_CONNECTIONS_KEY,
    NamedConnectionRoutes,
    ResolvedNamedConnection,
)
from app.services.named_connections.tool_routing import routed_execute
from app.services.work_role_model.effective import UNRESTRICTED, HeldRole, WorkRoleGrant
from app.tool_contracts.connection_write_access import CODE_GRANT_INVALID, connection_write_refusal
from app.tool_contracts.context import ToolContext

WRITE, READ, UNKNOWN = "add_jira_comment", "get_jira_ticket", "no_such_tool"
JIRA = "https://jira.example.test"
OPS = ResolvedNamedConnection("id-ops", "jira", "ops", "workspace", frozenset({"OPS"}),
                              {"jira_url": JIRA, "jira_token": "fake-ops"})
PARAMS = {WRITE: {"ticket_id": "OPS-1", "comment": "x"}, READ: {"ticket_id": "OPS-1"}}


class _Answers:
    def __init__(self, answer: Any) -> None:
        self.answer = answer

    def connection_write_refusal(self, tool_name: str, connection_id: str | None,
                                 connection_label: str = "") -> Any:
        return self.answer


class _WrongSignature:
    def connection_write_refusal(self) -> None:
        return None


class _Raises:
    def connection_write_refusal(self, tool_name: str, connection_id: str | None,
                                 connection_label: str = "") -> None:
        raise RuntimeError("grant unavailable")


INVALID_GRANTS = [
    pytest.param(object(), id="unknown-object"),
    pytest.param({}, id="empty-dict"),
    pytest.param({"enforced": True, "roles": []}, id="serialized-grant"),
    pytest.param(False, id="false"),
    pytest.param("", id="empty-string"),
    pytest.param(SimpleNamespace(enforced=True, roles=()), id="method-missing"),
    pytest.param(SimpleNamespace(connection_write_refusal=None), id="method-none"),
    pytest.param(SimpleNamespace(connection_write_refusal="allow"), id="method-not-callable"),
    pytest.param(WorkRoleGrant, id="class-not-instance"),
]


def _grant(*connection_ids: str) -> WorkRoleGrant:
    role = HeldRole(id="r", key="r", name="Engineer", trusted=False, delivery_connections="selected",
                    connection_ids=connection_ids, command_allow=(), command_deny=(), functions=(),
                    entries=("connector:*:write",))
    return WorkRoleGrant(workspace_id="ws", user_id="u", enforced=True, roles=(role,))


def _ask(grant: object, tool_name: str, connection_id: str | None = "id-ops") -> dict[str, Any] | None:
    return connection_write_refusal(SimpleNamespace(work_role_grant=grant), tool_name, connection_id, "ops")


async def _route(tool_name: str, grant: object, ran: list[str | None]) -> Any:
    async def execute(_params: dict, context: ToolContext) -> dict:
        ran.append(context.connection_id)
        return {"ok": True}

    config = {"jira_url": JIRA, "jira_token": "fake-default", NAMED_CONNECTIONS_KEY: NamedConnectionRoutes((OPS,))}
    context = ToolContext(user_id="u", project_ids=["ws"], roles=[], session_id="s", project_config=config,
                          work_role_grant=grant)
    return await routed_execute(tool_name, PARAMS[tool_name], context, execute)


@pytest.mark.parametrize("grant", INVALID_GRANTS)
@pytest.mark.parametrize("tool_name", [WRITE, UNKNOWN])
def test_an_invalid_grant_refuses_a_write_and_a_tool_of_unknown_risk(grant: object, tool_name: str) -> None:
    refused = _ask(grant, tool_name)
    assert refused is not None
    assert (refused["code"], refused["state"], refused["policy"]) == (CODE_GRANT_INVALID, "denied", "work_role")
    assert (refused["tool_name"], refused["connection_id"]) == (tool_name, "id-ops")
    assert "'ops'" in refused["error"] and refused["message"] == refused["error"]


@pytest.mark.parametrize("grant", INVALID_GRANTS)
def test_an_invalid_grant_leaves_reads_alone(grant: object) -> None:
    assert _ask(grant, READ) is None


def test_a_class_is_refused_even_when_the_shifted_arguments_would_name_a_read_tool() -> None:
    # Called on the class, the connection id would arrive as the tool name.
    refused = _ask(WorkRoleGrant, WRITE, READ)
    assert refused is not None and refused["code"] == CODE_GRANT_INVALID


@pytest.mark.parametrize("answer", [False, True, "", "refused", [], 0])
def test_an_answer_outside_the_contract_is_a_refusal(answer: object) -> None:
    refused = _ask(_Answers(answer), WRITE)
    assert refused is not None and refused["code"] == CODE_GRANT_INVALID


def test_an_absent_grant_narrows_nothing() -> None:
    assert _ask(None, WRITE) is None
    assert connection_write_refusal(SimpleNamespace(), WRITE, "id-ops") is None


def test_a_valid_grant_keeps_its_own_decision() -> None:
    assert _ask(UNRESTRICTED, WRITE) is None
    assert _ask(_grant("id-ops"), WRITE) is None
    assert _ask(_grant(), READ) is None
    refused = _ask(_grant("id-other"), WRITE)
    assert refused is not None and refused["code"] == "role_connection_not_granted"
    own = {"error": "no", "code": "own"}
    assert _ask(_Answers(None), WRITE) is None and _ask(_Answers(own), WRITE) is own


@pytest.mark.parametrize("grant", INVALID_GRANTS)
async def test_the_routing_runs_no_write_but_runs_the_read_with_an_invalid_grant(grant: object) -> None:
    ran: list[str | None] = []
    assert (await _route(WRITE, grant, ran))["code"] == CODE_GRANT_INVALID and ran == []
    assert await _route(READ, grant, ran) == {"ok": True} and ran == ["id-ops"]


@pytest.mark.parametrize(("grant", "error"), [(_WrongSignature(), TypeError), (_Raises(), RuntimeError)])
async def test_a_grant_that_fails_when_asked_runs_nothing(grant: object, error: type[Exception]) -> None:
    ran: list[str | None] = []
    with pytest.raises(error):
        await _route(WRITE, grant, ran)
    assert ran == []


@pytest.mark.parametrize("grant", [None, UNRESTRICTED, _grant("id-ops")])
async def test_the_routing_runs_the_write_without_a_grant_or_with_one_that_allows_it(grant: object) -> None:
    ran: list[str | None] = []
    assert await _route(WRITE, grant, ran) == {"ok": True} and ran == ["id-ops"]
