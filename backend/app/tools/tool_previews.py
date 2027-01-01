"""A tool call's own change preview: the registered tool's, or the request a custom REST operation would send."""

from __future__ import annotations

from typing import Any


async def build_tool_change_preview(tool_name: str, params: dict[str, Any], context: Any) -> dict[str, Any] | None:
    if str(tool_name or "").startswith("rest__"):
        # A custom REST operation is a database row, not a registry tool.
        from ..services.rest_connector.preview import rest_change_preview

        return await rest_change_preview(tool_name, params, context)
    # The registry loads the tools, and some of them build their preview here.
    from .registry import TOOL_REGISTRY

    preview = getattr(TOOL_REGISTRY.get(tool_name), "preview", None)
    if preview is None:
        return None
    payload = await preview(params, context)
    if not isinstance(payload, dict):
        return None
    payload.setdefault("toolName", tool_name)
    return payload


__all__ = ["build_tool_change_preview"]
