"""A role follows the current read/write class of REST and plugin tools within one running process, also through a
grant that was resolved before the change."""
from __future__ import annotations

from collections.abc import Iterator

import pytest
from octryx_plugins.base import BasePlugin, PluginMetadata, PluginToolDefinition

from app.models.runtime.work_role_model import (
    WorkRole,
    WorkRoleAssignment,
    WorkRoleFunction,
    WorkRoleFunctionLink,
    WorkspaceWorkRoleSettings,
)
from app.plugins.core import manager
from app.services.rest_connector.definitions import create_definition, update_operation
from app.services.work_role_model.effective import WorkRoleGrant, effective_permission
from app.services.work_role_model.grant_checks import tool_refusal
from app.tool_contracts.metadata import clear_plugin_tool_metadata
from app.tool_contracts.rest_tool_classes import forget_rest_tools
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.policy_engine_support import make_user
from tests.work_role_support import assign_seed_role

PLUGIN_TOOL = "role_probe_plugin_tool"


class ProbePlugin(BasePlugin):
    metadata = PluginMetadata(id="role_probe", name="Role probe", version="1.0.0", description="Role probe")

    def __init__(self, risk: str) -> None:
        self.risk = risk

    def get_tools(self) -> list[PluginToolDefinition]:
        return [PluginToolDefinition(PLUGIN_TOOL, "Probe", {"type": "object"}, risk=self.risk)]

    async def execute(self, params, context):
        return {"success": True}


@pytest.fixture(autouse=True)
def _clean_dynamic_state() -> Iterator[None]:
    clear_plugin_tool_metadata()
    forget_rest_tools()
    yield
    clear_plugin_tool_metadata()
    forget_rest_tools()


async def _enforced_workspace(db) -> str:
    workspace = await seed_workspace(db)
    db.add(WorkspaceWorkRoleSettings(project_id=workspace, role_based_tools=True))
    await db.flush()
    return workspace


async def _viewer(db, workspace: str) -> str:
    member = await seed_member(db, workspace_id=workspace, role="member")
    await assign_seed_role(db, workspace, "viewer", user_id=member)
    await db.commit()
    return member


async def _writer(db, workspace: str) -> str:
    # A member whose only role grants risk:write.
    member = await seed_member(db, workspace_id=workspace, role="member")
    function = WorkRoleFunction(key="probe_writes", name="Probe writes", description="", project_id=workspace,
                                tools_json=["risk:write"])
    role = WorkRole(key="probe_writer", name="Probe writer", description="", project_id=workspace,
                    command_policy_json={"allow": [], "deny": []}, connection_ids_json=[])
    db.add_all([function, role])
    await db.flush()
    db.add_all([WorkRoleFunctionLink(role_id=role.id, function_id=function.id),
                WorkRoleAssignment(project_id=workspace, role_id=role.id, subject_kind="user", user_id=member,
                                   subject_key=member)])
    await db.commit()
    return member


async def _grants(db, workspace: str, viewer: str, writer: str) -> tuple[WorkRoleGrant, WorkRoleGrant]:
    return await effective_permission(db, viewer, workspace), await effective_permission(db, writer, workspace)


def _assert_class(grants: tuple[WorkRoleGrant, WorkRoleGrant], tool_name: str, risk: str) -> None:
    reads, writes = (tool_refusal(grant, tool_name) for grant in grants)
    refused, allowed = (writes, reads) if risk == "read" else (reads, writes)
    assert allowed is None, f"{tool_name} is {risk}, but the role that covers it was refused"
    assert refused is not None and refused["code"] == "role_tool_not_granted"


@pytest.mark.asyncio
async def test_roles_follow_a_rest_operation_that_switches_between_read_and_write(db):
    workspace = await _enforced_workspace(db)
    viewer, writer = await _viewer(db, workspace), await _writer(db, workspace)
    admin = await make_user(db, admin=True)
    definition = await create_definition(db, {
        "key": "probe", "name": "Probe", "auth": {"scheme": "bearer"},
        "operations": [{"op_key": "search_tickets", "method": "POST", "path": "/tickets/search"}],
    }, actor_user_id=admin)
    operation = definition["operations"][0]
    held = await _grants(db, workspace, viewer, writer)

    for risk in ("read", "write", "read"):
        await update_operation(db, definition["id"], operation["id"], {"enabled": True, "read_only": risk == "read"})
        _assert_class(await _grants(db, workspace, viewer, writer), operation["tool_name"], risk)
        _assert_class(held, operation["tool_name"], risk)


@pytest.mark.asyncio
async def test_roles_follow_a_plugin_tool_that_switches_between_read_and_write(db, monkeypatch):
    workspace = await _enforced_workspace(db)
    viewer, writer = await _viewer(db, workspace), await _writer(db, workspace)
    held = await _grants(db, workspace, viewer, writer)

    for risk in ("write", "read", "write"):
        monkeypatch.setattr(manager, "PLUGIN_INSTANCES", {"role_probe": ProbePlugin(risk)})
        manager.refresh_plugin_tool_metadata()
        _assert_class(await _grants(db, workspace, viewer, writer), PLUGIN_TOOL, risk)
        _assert_class(held, PLUGIN_TOOL, risk)
