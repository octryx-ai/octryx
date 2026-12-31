"""Registers the read-only Kubernetes and AWS tools on the Knowledge MCP server. No schema has a ``project_id``: the
Workspace is the connection's."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from app.services.mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from app.services.mcp_tool_call import Call

# With several connections of a connector, `connection` (an id or name) or the cluster/account names one;
# the Workspace-credential rule (no host kubeconfig, no platform service account) applies to that connection.


def register(server: FastMCP, call: Call) -> None:
    _register_list_aws_eks_clusters(server, call)
    _register_list_aws_ec2_instances(server, call)
    _register_list_aws_rds_instances(server, call)
    _register_list_aws_cloudwatch_alarms(server, call)
    _register_aws_read_operation(server, call)
    _register_aws_topology_snapshot(server, call)


def _register_list_aws_eks_clusters(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_aws_eks_clusters"])
    async def list_aws_eks_clusters(
        account_id: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(ctx, "list_aws_eks_clusters", {"connection": connection, "account_id": account_id})


def _register_list_aws_ec2_instances(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_aws_ec2_instances"])
    async def list_aws_ec2_instances(
        limit: int | None = None,
        account_id: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_aws_ec2_instances",
            {"connection": connection, "account_id": account_id, "limit": limit},
        )


def _register_list_aws_rds_instances(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_aws_rds_instances"])
    async def list_aws_rds_instances(
        limit: int | None = None,
        account_id: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_aws_rds_instances",
            {"connection": connection, "account_id": account_id, "limit": limit},
        )


def _register_list_aws_cloudwatch_alarms(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_aws_cloudwatch_alarms"])
    async def list_aws_cloudwatch_alarms(
        limit: int | None = None,
        account_id: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_aws_cloudwatch_alarms",
            {"connection": connection, "account_id": account_id, "limit": limit},
        )


def _register_aws_read_operation(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["aws_read_operation"])
    async def aws_read_operation(
        service: str,
        operation: str,
        arguments: dict[str, Any] | list[str] | None = None,
        timeout_seconds: int | None = None,
        max_items: int | None = None,
        account_id: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "aws_read_operation",
            {
                "connection": connection,
                "account_id": account_id,
                "service": service,
                "operation": operation,
                "arguments": arguments,
                "timeout_seconds": timeout_seconds,
                "max_items": max_items,
            },
        )


def _register_aws_topology_snapshot(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["aws_topology_snapshot"])
    async def aws_topology_snapshot(
        services: list[str] | None = None,
        regions: list[str] | None = None,
        max_items: int | None = None,
        max_nodes: int | None = None,
        waf_scope: str | None = None,
        diagram_brief: bool | None = None,
        diagram_detail: str | None = None,
        account_id: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "aws_topology_snapshot",
            {
                "connection": connection,
                "account_id": account_id,
                "services": services,
                "regions": regions,
                "max_items": max_items,
                "max_nodes": max_nodes,
                "waf_scope": waf_scope,
                "diagram_brief": diagram_brief,
                "diagram_detail": diagram_detail,
            },
        )
