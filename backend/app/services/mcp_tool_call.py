"""How the Knowledge MCP registrations run a tool: context, tool name and arguments in, the tool's result out."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from mcp.server.fastmcp import Context

Call = Callable[[Context | None, str, dict[str, Any]], Awaitable[dict[str, Any]]]

__all__ = ["Call"]
