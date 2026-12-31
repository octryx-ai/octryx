"""Register installed ledger contributions and episode summaries."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from app.connector_registry import providers, resolve

from ..db import async_session_factory
from .mcp_governed_knowledge_tools import AuthenticatedContext, mcp_caller
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS
from .mcp_knowledge_episode import run_episode_summary


def _present(arguments: dict[str, Any]) -> dict[str, Any]:
    # Unset optional arguments stay absent, so the tool applies its own defaults and bounds.
    return {key: value for key, value in arguments.items() if value is not None}


def register_knowledge_ledger_tools(server: FastMCP, authenticate: AuthenticatedContext) -> None:
    for spec in providers().values():
        if spec.ledger_registration:
            resolve(spec.ledger_registration)(server, authenticate)

    @server.tool(description=MCP_DESCRIPTIONS["episode_summary"])
    async def episode_summary(
        summary: str,
        client_session_id: str,
        title: str | None = None,
        products: list[str] | None = None,
        version: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        caller = mcp_caller(ctx, authenticate)
        arguments = _present(
            {
                "summary": summary,
                "client_session_id": client_session_id,
                "title": title,
                "products": products,
                "version": version,
            }
        )
        async with async_session_factory() as db:
            result = await run_episode_summary(db, caller=caller, arguments=arguments)
            await db.commit()
            return result


__all__ = ["register_knowledge_ledger_tools"]
