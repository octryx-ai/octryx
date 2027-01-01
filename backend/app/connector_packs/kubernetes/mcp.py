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
    _register_list_k8s_namespaces(server, call)
    _register_list_k8s_pods(server, call)
    _register_get_k8s_deployments(server, call)
    _register_list_k8s_statefulsets(server, call)
    _register_list_k8s_services(server, call)
    _register_list_k8s_ingresses(server, call)
    _register_list_k8s_nodes(server, call)
    _register_get_k8s_events(server, call)
    _register_get_k8s_resource_usage(server, call)
    _register_describe_k8s_pod(server, call)
    _register_describe_k8s_deployment(server, call)
    _register_describe_k8s_node(server, call)


def _register_list_k8s_namespaces(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_k8s_namespaces"])
    async def list_k8s_namespaces(
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(ctx, "list_k8s_namespaces", {"connection": connection, "cluster": cluster})


def _register_list_k8s_pods(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_k8s_pods"])
    async def list_k8s_pods(
        namespace: str,
        label_selector: str | None = None,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_k8s_pods",
            {"connection": connection, "cluster": cluster, "namespace": namespace, "label_selector": label_selector},
        )


def _register_get_k8s_deployments(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["get_k8s_deployments"])
    async def get_k8s_deployments(
        namespace: str,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "get_k8s_deployments",
            {"connection": connection, "cluster": cluster, "namespace": namespace},
        )


def _register_list_k8s_statefulsets(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_k8s_statefulsets"])
    async def list_k8s_statefulsets(
        namespace: str,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_k8s_statefulsets",
            {"connection": connection, "cluster": cluster, "namespace": namespace},
        )


def _register_list_k8s_services(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_k8s_services"])
    async def list_k8s_services(
        namespace: str,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_k8s_services",
            {"connection": connection, "cluster": cluster, "namespace": namespace},
        )


def _register_list_k8s_ingresses(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_k8s_ingresses"])
    async def list_k8s_ingresses(
        namespace: str,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "list_k8s_ingresses",
            {"connection": connection, "cluster": cluster, "namespace": namespace},
        )


def _register_list_k8s_nodes(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["list_k8s_nodes"])
    async def list_k8s_nodes(
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(ctx, "list_k8s_nodes", {"connection": connection, "cluster": cluster})


def _register_get_k8s_events(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["get_k8s_events"])
    async def get_k8s_events(
        namespace: str,
        pod: str | None = None,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "get_k8s_events",
            {"connection": connection, "cluster": cluster, "namespace": namespace, "pod": pod},
        )


def _register_get_k8s_resource_usage(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["get_k8s_resource_usage"])
    async def get_k8s_resource_usage(
        namespace: str,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "get_k8s_resource_usage",
            {"connection": connection, "cluster": cluster, "namespace": namespace},
        )


def _register_describe_k8s_pod(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["describe_k8s_pod"])
    async def describe_k8s_pod(
        namespace: str,
        pod: str,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "describe_k8s_pod",
            {"connection": connection, "cluster": cluster, "namespace": namespace, "pod": pod},
        )


def _register_describe_k8s_deployment(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["describe_k8s_deployment"])
    async def describe_k8s_deployment(
        namespace: str,
        name: str,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "describe_k8s_deployment",
            {"connection": connection, "cluster": cluster, "namespace": namespace, "name": name},
        )


def _register_describe_k8s_node(server: FastMCP, call: Call) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["describe_k8s_node"])
    async def describe_k8s_node(
        node: str,
        cluster: str | None = None,
        connection: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(ctx, "describe_k8s_node", {"connection": connection, "cluster": cluster, "node": node})
