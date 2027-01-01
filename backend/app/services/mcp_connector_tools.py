"""Read-only tools of the installed connectors on the Knowledge MCP. Each runs the same chat tool class behind the
chat's dispatch gates."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import httpx

from app.connector_registry import mcp_classes, providers
from app.tool_contracts.context import ToolContext
from app.tool_contracts.metadata import get_tool_definition_metadata

from ..tools.knowledge_evidence import authorized_workspace
from ..tools.visibility import connector_activation_decision
from .classification_tool_policy import classification_tool_decision
from .mcp_extra_scope import chat_tool_project_config, refusal
from .mcp_infra_tools import ACCESS_RULES, audit_platform_credentials, with_data_notice
from .mcp_providers.contract import DEACTIVATED, ProviderAccess
from .mcp_read_only_tools import require_read_only
from .named_connections.route_planner import plan_route
from .named_connections.tool_routing import routed_execute
from .policy_evaluation.request_principal import policy_principal_scope
from .tool_access_policy import tool_project_policy_decision
from .tool_approval.rules import tool_approval_requirement

CONNECTOR_NOT_ACTIVE = "connector_not_active"
CONNECTOR_NOT_CONFIGURED = "connector_not_configured"


def _not_active(connector: str) -> dict[str, Any]:
    return refusal("denied", CONNECTOR_NOT_ACTIVE, f"The {connector} connector is deactivated for this Workspace.")


def _not_configured(connector: str) -> dict[str, Any]:
    return refusal(
        "needs_configuration",
        CONNECTOR_NOT_CONFIGURED,
        f"This Workspace has no {connector} connection configured.",
    )


POLICY_DENIED = refusal(
    "denied", "tool_denied_by_project_policy", "The Workspace tool policy does not allow this tool."
)
APPROVAL_REQUIRED = refusal(
    "denied",
    "approval_required",
    "The Workspace approval policy requires an approval for this tool; run it in Octryx.",
)
REQUEST_FAILED = refusal("unavailable", "connector_request_failed", "The connector request failed.")


def credentials_refusal(access: ProviderAccess, reason: str) -> dict[str, Any]:
    return refusal("needs_configuration", reason, access.refusals[reason])


class McpConnectorReadTool:
    def __init__(self, tool: Any, *, connector: str | None = None, access: ProviderAccess | None = None) -> None:
        self.name = str(tool.name)
        metadata = get_tool_definition_metadata(self.name)
        if not (metadata.owner_type == "connector" and metadata.connector) and not (connector and access):
            raise ValueError(f"Not a connector tool: {self.name}")
        require_read_only(self.name)
        self.connector = metadata.connector or connector
        self._access = access
        self._tool = tool

    def _activation_refusal(self, config: dict[str, Any]) -> dict[str, Any] | None:
        if self._access is not None:
            reason = self._access.activation(config)
            if reason is None:
                return None
            if reason in self._access.refusals:
                return credentials_refusal(self._access, reason)
            return _not_active(self.connector) if reason == DEACTIVATED else _not_configured(self.connector)
        active, reason, _ = connector_activation_decision(self.connector, config)
        if active:
            return None
        return _not_active(self.connector) if reason == DEACTIVATED else _not_configured(self.connector)

    async def execute(self, params: dict, context: ToolContext) -> dict[str, Any]:
        result = await self._execute(params, context)
        return with_data_notice(result) if self._access is not None else result

    async def _execute(self, params: dict, context: ToolContext) -> dict[str, Any]:
        authorized = await authorized_workspace(params, context)
        if type(authorized) is dict:
            return authorized
        config = await chat_tool_project_config(
            context.db, user_id=str(context.user_id), workspace_id=authorized.project_id
        )
        if not tool_project_policy_decision(self.name, config).allowed:
            return dict(POLICY_DENIED)
        async with policy_principal_scope(str(context.user_id or "") or None, session_id=context.session_id or None):
            classified = classification_tool_decision(self.name, config, params)  # for this caller
        if not classified.allowed:
            return refusal("denied", classified.reason, classified.message)
        # With named connections the activation and credential rule apply to the connection
        # the call runs on, after routing; without them to the Workspace's one connection.
        routed = not plan_route(self.name, params, config).passthrough
        refused = None if routed else self._activation_refusal(config)
        if refused is not None:
            return refused
        if tool_approval_requirement(self.name, config).required:
            return dict(APPROVAL_REQUIRED)

        async def run(call_params: dict, call_context: ToolContext) -> dict[str, Any]:
            connection_config = call_context.project_config
            refused = self._activation_refusal(connection_config) if routed else None
            if refused is not None:
                return refused
            opt_in = self._access.platform_opt_in(connection_config) if self._access is not None else None
            if opt_in:
                await audit_platform_credentials(
                    context, connector=self.connector, opt_in=opt_in, tool_name=self.name,
                    workspace_id=authorized.project_id, connection_id=call_context.connection_id,
                )
            return await self._tool.execute(call_params, call_context)

        try:
            # The connection of the requested scope, exactly as in the chat dispatch.
            return await routed_execute(self.name, params, replace(context, project_config=config), run)
        except httpx.HTTPError:
            # No connector URL, status text or response body reaches the MCP caller.
            return dict(REQUEST_FAILED)


def _connector_tools() -> dict[str, Any]:
    tools = []
    ledger = {}
    for key in sorted(providers(), key=lambda k: providers()[k].knowledge_order):
        for cls in mcp_classes(key):
            if cls.name in providers()[key].ledger:
                require_read_only(cls.name)
                ledger[cls.name] = cls()
            else:
                tools.append(McpConnectorReadTool(cls(), connector=key, access=ACCESS_RULES.get(key)))
    served: dict[str, Any] = {tool.name: tool for tool in tools}
    served.update(ledger)
    return served


CONNECTOR_MCP_TOOLS: dict[str, Any] = _connector_tools()

__all__ = [
    "CONNECTOR_MCP_TOOLS",
    "CONNECTOR_NOT_ACTIVE",
    "CONNECTOR_NOT_CONFIGURED",
    "McpConnectorReadTool",
    "credentials_refusal",
]
