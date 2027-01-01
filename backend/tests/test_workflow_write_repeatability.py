"""Whether one tool call may be repeated comes from stored metadata, read before anything is decided."""

from __future__ import annotations

import httpx
import pytest

from app.models import SafeModeState
from app.services.rest_connector.definitions import update_operation
from app.services.rest_connector.executor import execute_rest_tool
from app.services.workflow_runs.platform import dispatch
from app.services.workflow_runs.platform.write_repeatability import ONCE, READ, REPEATABLE, UNKNOWN, repeatability
from app.tool_definitions.rest_tool_classes import forget_rest_tools
from app.tools import registry
from tests.egress_support import public_source_dns  # noqa: F401 - fixture
from tests.mcp_capability_support import (
    BRIDGE_TOOL,
    DIRECT_WRITE_TOOL,
    SERVER,
    WRITE_TOOL,
    create_mcp_workspace,
    enable_capability,
    mirror_tools,
)
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.rest_connector.rest_connector_executor_support import _context
from tests.services.rest_connector.rest_connector_writes_support import (  # noqa: F401
    CREATE,
    LIST,
    UPDATE,
    _admin,
    _setup,
    api,
    fresh_view,
)
from tests.test_run_action_root import _run

pytestmark = pytest.mark.asyncio
BRIDGE = {"server_name": SERVER, "tool_name": WRITE_TOOL, "arguments": {}}


@pytest.mark.parametrize(("tool", "capability", "expected"), [
    ("get_jira_ticket", "read_only", READ), ("add_jira_comment", "deliver", ONCE), ("http_request", "deliver", ONCE),
    ("run_cli_command", "read_only", READ), ("run_cli_command", "change", ONCE), ("bash", "change", ONCE),
    ("admin_list_users", "read_only", READ), ("admin_create_user", "deliver", ONCE), ("batch", "read_only", UNKNOWN),
    ("python_exec_code", "read_only", UNKNOWN), ("run_flow_nightly", "deliver", UNKNOWN), ("nobody_knows", "deliver", UNKNOWN),
    ("prepare_gitlab_repository", "change", REPEATABLE), ("mcp__broken", "deliver", UNKNOWN),
])
async def test_a_built_in_tool_is_classified_by_its_declared_risk(db, tool, capability, expected):
    assert await repeatability(db, None, tool, {}, capability) == expected


async def test_a_rest_operation_is_read_from_its_row_when_nothing_is_loaded(db):
    definition, operations = await _setup(db)
    for tool, expected in ((LIST, READ), (CREATE, ONCE), (UPDATE, ONCE), ("rest__desk__gone", UNKNOWN)):
        forget_rest_tools()
        assert await repeatability(db, None, tool, {}, "deliver") == expected
    await update_operation(db, definition["id"], operations["update_ticket"]["id"], {"idempotent": True})
    forget_rest_tools()
    assert await repeatability(db, None, UPDATE, {}, "deliver") == REPEATABLE


@pytest.mark.parametrize(("risk", "expected"), [("read", READ), ("write", ONCE), ("admin", ONCE), ("unknown", UNKNOWN)])
async def test_an_mcp_tool_is_classified_by_its_workspace_binding(db, risk, expected):
    workspace = await create_mcp_workspace(db)
    await mirror_tools(db, workspace, [WRITE_TOOL])
    await enable_capability(db, workspace, WRITE_TOOL, risk=risk)
    for tool, arguments in ((DIRECT_WRITE_TOOL, {}), (BRIDGE_TOOL, BRIDGE)):
        assert await repeatability(db, workspace.project.id, tool, arguments, "deliver") == expected
    assert await repeatability(db, None, DIRECT_WRITE_TOOL, {}, "deliver") == UNKNOWN


@pytest.fixture
def sent(monkeypatch):
    calls = []

    async def execute(tool, _arguments, _context):
        calls.append(tool)
        return {"status": "ok"}

    monkeypatch.setattr(registry, "execute_tool_with_plugins", execute)
    return calls


@pytest.mark.usefixtures("scripted_pool")
async def test_an_emergency_stop_holds_writes_whose_metadata_was_not_loaded(db, tmp_path, sent):
    run, _local, _root = await _run(db, tmp_path, "github")
    await _setup(db)
    db.add(SafeModeState(project_id=run.project_id, state="active", reason="storm"))
    await db.flush()
    for tool, arguments in ((CREATE, {}), (DIRECT_WRITE_TOOL, {}), (BRIDGE_TOOL, BRIDGE), ("bash", {})):
        forget_rest_tools()
        held = await dispatch.dispatch_tool(db, run, tool, arguments, capability_class="deliver")
        assert held.result.get("code") == "emergency_stop", tool
        forget_rest_tools()
        held = await dispatch.dispatch_as(db, user_id=run.requested_by, project_id=run.project_id, tool=tool,
                                          arguments=arguments, capability_class="deliver")
        assert held.result.get("code") == "emergency_stop", tool
    assert (await dispatch.dispatch_tool(db, run, LIST, {}, capability_class="read_only")).ok and sent == [LIST]


@pytest.mark.usefixtures("public_source_dns")
@pytest.mark.parametrize("status", [400, 409, 500, 503])
async def test_a_rest_refusal_carries_the_answered_status(db, api, status):  # noqa: F811
    api.answer = lambda _request: httpx.Response(status, json={"message": "no"})
    await _setup(db)
    result = await execute_rest_tool(CREATE, {"body": {"title": "x"}}, _context(db, (await _admin(db)).id))
    assert (result["code"], result["status_code"]) == ("http_error", status)


@pytest.mark.usefixtures("public_source_dns")
async def test_a_rest_call_without_an_answer_carries_no_status(db, api):  # noqa: F811
    def lost(_request):
        raise httpx.ReadTimeout("lost")

    api.answer = lost
    await _setup(db)
    result = await execute_rest_tool(CREATE, {"body": {"title": "x"}}, _context(db, (await _admin(db)).id))
    assert result["code"] == "request_failed" and "status_code" not in result


async def test_delegation_is_declared_by_metadata_not_a_special_workflow_branch(db, monkeypatch):
    from app.services import tool_repeatability as calls
    from app.tool_definitions import ToolDefinitionMetadata, get_tool_definition_metadata

    assert get_tool_definition_metadata("batch").execution_effect == "delegated"
    metadata = ToolDefinitionMetadata(risk="read", execution_effect="delegated")
    monkeypatch.setattr(calls, "get_tool_definition_metadata", lambda _name: metadata)
    assert await repeatability(db, None, "other_dispatcher", {}, "read_only") == UNKNOWN
