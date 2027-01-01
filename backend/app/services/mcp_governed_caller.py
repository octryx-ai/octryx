"""The caller of a governed MCP tool and the runner contract that takes it. Holds no tool and no policy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

WORKSPACE_HEADER = "x-octryx-workspace"
SESSION_HEADER = "x-octryx-session"
CHAT_TRANSPORT = "chat"


@dataclass(frozen=True, slots=True)
class McpCaller:
    # From the verified OAuth token and the connection, never from tool arguments.

    user_id: str
    grant_id: str | None
    scopes: tuple[str, ...]
    bound_project_ids: tuple[str, ...] = ()
    workspace_header: str | None = None
    client_name: str = "mcp-client"
    request_ref: str | None = None
    # "mcp" for the native protocol, "http" for the REST tool endpoint; recorded in the audit row.
    transport: str = "mcp"
    session_key: str | None = None
    # Claude Code's tool_use id of this MCP call (``_meta["claudecode/toolUseId"]``), native MCP only.
    tool_use_id: str | None = None
    # Only the chat transport sets this, after write confirmation.
    chat_session_id: str | None = None


class GovernedMcpToolRunner(Protocol):
    async def __call__(
        self, db: AsyncSession, *, caller: McpCaller, tool_name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]: ...


__all__ = ["CHAT_TRANSPORT", "SESSION_HEADER", "WORKSPACE_HEADER", "GovernedMcpToolRunner", "McpCaller"]
