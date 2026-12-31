"""The person and the Workspace an Engineering Knowledge Pack tool call acts for, both owned by the server."""

from __future__ import annotations

from ...services.engineering_knowledge.pack_access import PackAccessError, PackActor, resolve_pack_actor
from ..context import ToolContext


def _workspaces(context: ToolContext) -> list[str]:
    anchor = str((context.project_config or {}).get("project_id") or "").strip()
    if anchor:
        return [anchor]
    return list(dict.fromkeys(str(item or "").strip() for item in context.project_ids or [] if str(item or "").strip()))


async def reading_pack_actor(context: ToolContext) -> PackActor:
    # Without one clear Workspace a reader sees no draft that belongs to one.
    workspaces = _workspaces(context)
    workspace_id = workspaces[0] if len(workspaces) == 1 else None
    return await resolve_pack_actor(
        context.db,
        context.user_id,
        workspace_id=workspace_id,
        # Only the server sets the MCP caller; a chat has none and acts with the person's own rights.
        bound_workspace_ids=context.mcp_caller.bound_project_ids if context.mcp_caller is not None else (),
    )


async def changing_pack_actor(context: ToolContext) -> PackActor:
    if len(_workspaces(context)) > 1:
        raise PackAccessError(
            "workspace_ambiguous",
            "A pack draft belongs to one Workspace; run the call in a session of exactly one.",
            state="needs_clarification",
        )
    return await reading_pack_actor(context)


__all__ = ["changing_pack_actor", "reading_pack_actor"]
