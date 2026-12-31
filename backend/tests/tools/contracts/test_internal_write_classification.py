"""Built-in tools that change platform or repository state are internal writes, and classified names are real tools."""

from __future__ import annotations

import pytest

import app.tools.registry as registry_module
from app.services.mcp_registry_tools import served_definitions
from app.services.tool_access_policy import tool_project_policy_decision
from app.services.workflow_runs.octryx.phase_view import _tools
from app.tool_contracts.capability_requirements import CAPABILITY_CHANGE, tool_required_capability
from app.tool_contracts.catalog import BUILT_IN_TOOL_NAMES
from app.tool_contracts.classification import (
    CHANGE_ONLY_DEFINITION_NAMES,
    CORE_DEFINITION_NAMES,
    PLAN_EXCLUDED_DEFINITION_NAMES,
)
from app.tool_contracts.context import ToolContext
from app.tool_contracts.metadata import get_tool_definition_metadata, is_tool_definition_available_for_agent_type
from app.tool_contracts.surfaces import SESSION_CHANGE_TOOLS
from app.tool_contracts.write_risk import BUILT_IN_INTERNAL_WRITE_DEFINITION_NAMES

_PACK_DRAFT_WRITES = ("pack_draft_create", "pack_draft_add_item", "pack_draft_finalize")
_INTERNAL_WRITES = (
    *_PACK_DRAFT_WRITES,
    "build_engineering_knowledge_pack",
    "run_design_trace_sync_workflow",
    "snapshot_create",
    "worktree_create",
)
_PACK_READS = ("engineering_pack_get", "engineering_pack_search", "engineering_pack_retrieve")


def _context(capability_class: str) -> ToolContext:
    state = {"class": capability_class, "enforced": True, "source": "test", "escalation_decision": None}
    return ToolContext(
        user_id="u1", project_ids=[], roles=[], session_id="s1", project_config={}, run_capability=state
    )


@pytest.fixture
def dispatched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    async def fake_dispatch(tool_name, params, context):
        calls.append(tool_name)
        return {"ok": True}

    monkeypatch.setattr(registry_module, "_dispatch_registered_tool", fake_dispatch)
    return calls


@pytest.mark.parametrize("tool_name", _INTERNAL_WRITES)
def test_an_internal_write_has_write_metadata(tool_name: str) -> None:
    metadata = get_tool_definition_metadata(tool_name)
    assert tool_name in BUILT_IN_INTERNAL_WRITE_DEFINITION_NAMES
    assert (metadata.owner_type, metadata.risk) == ("built_in", "write")
    assert metadata.mutates_state and metadata.approval_required and metadata.audit_required
    assert tool_required_capability(tool_name) == CAPABILITY_CHANGE


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_name", _INTERNAL_WRITES)
async def test_a_read_only_run_refuses_an_internal_write_before_dispatch(tool_name: str, dispatched) -> None:
    result = await registry_module.execute_tool(tool_name, {}, _context("read_only"))
    refusal = result["capability_refusal"]
    assert (refusal["run_capability"], refusal["required_capability"]) == ("read_only", "change")
    assert dispatched == []


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_name", _PACK_DRAFT_WRITES)
async def test_a_change_run_still_dispatches_the_pack_draft_tools(tool_name: str, dispatched) -> None:
    assert "error" not in await registry_module.execute_tool(tool_name, {}, _context("change"))
    assert dispatched == [tool_name]


@pytest.mark.parametrize("tool_name", _PACK_DRAFT_WRITES)
def test_a_read_only_project_refuses_the_pack_draft_tools(tool_name: str) -> None:
    decision = tool_project_policy_decision(tool_name, {"tool_policy": {"mode": "read_only"}})
    assert (decision.allowed, decision.reason) == (False, "change_tool_in_read_only_project")
    assert not is_tool_definition_available_for_agent_type(tool_name, "diagnosis")
    assert not is_tool_definition_available_for_agent_type(tool_name, "plan")
    assert is_tool_definition_available_for_agent_type(tool_name, "change")


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_name", _INTERNAL_WRITES)
async def test_a_read_only_project_refuses_every_internal_write_before_dispatch(tool_name: str, dispatched) -> None:
    context = _context("change")
    context.project_config = {"tool_policy": {"mode": "read_only"}}
    result = await registry_module.execute_tool(tool_name, {}, context)
    assert result["policy"] == "project_read_only_tools", result
    assert dispatched == []


def test_the_session_endpoint_serves_exactly_the_pack_drafts_of_the_change_only_tools() -> None:
    assert SESSION_CHANGE_TOOLS == set(_PACK_DRAFT_WRITES) <= CHANGE_ONLY_DEFINITION_NAMES
    names = {tool["function"]["name"] for tool in served_definitions()}
    assert not names & CHANGE_ONLY_DEFINITION_NAMES, "a session that does not change is served none"
    changing = {tool["function"]["name"] for tool in served_definitions(change_tools=CHANGE_ONLY_DEFINITION_NAMES)}
    assert changing - names == SESSION_CHANGE_TOOLS


@pytest.mark.parametrize(("capability", "named"), [("change", True), ("deliver", True), ("read_only", False), ("", False)])
def test_only_a_changing_phase_names_the_pack_drafts_on_the_device(capability: str, named: bool) -> None:
    tools = _tools({"allowlist": list(_PACK_DRAFT_WRITES)}, capability)
    assert tools["allow"] == list(_PACK_DRAFT_WRITES) and tools["deny"] == []
    assert tools["on_device"] == ([f"mcp__octryx-knowledge__{name}" for name in _PACK_DRAFT_WRITES] if named else [])


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_name", _PACK_READS)
async def test_a_read_only_run_still_reads_packs(tool_name: str, dispatched) -> None:
    assert get_tool_definition_metadata(tool_name).risk == "read"
    assert "error" not in await registry_module.execute_tool(tool_name, {}, _context("read_only"))
    assert dispatched == [tool_name]


def test_workspace_navigation_and_kubectl_are_classified_under_their_defined_names() -> None:
    assert {"grep_workspace", "list_workspace_directory", "read_workspace_file"} <= CORE_DEFINITION_NAMES
    assert not {"search_workspace_files", "list_directory"} & CORE_DEFINITION_NAMES
    assert "run_kubectl" in PLAN_EXCLUDED_DEFINITION_NAMES
    assert PLAN_EXCLUDED_DEFINITION_NAMES <= BUILT_IN_TOOL_NAMES
    assert not is_tool_definition_available_for_agent_type("run_kubectl", "plan")
    assert is_tool_definition_available_for_agent_type("run_kubectl", "diagnosis")
