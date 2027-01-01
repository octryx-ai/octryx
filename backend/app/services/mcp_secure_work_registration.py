"""Tool names and signatures of the secure-work MCP tool surface (handlers: ``secure_work.agent_actions``)."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context

from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS


def register_secure_work_tools(server: Any, call: Any) -> None:
    # Registration order is the order ``tools/list`` shows.
    _register_item_lookup_tools(server, call)
    _register_item_record_tools(server, call)
    _register_item_progress_tools(server, call)
    _register_change_plan_tools(server, call)
    _register_delivery_tools(server, call)


def _register_item_lookup_tools(server: Any, call: Any) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["work_item_find"])
    async def work_item_find(work_item: str, ctx: Context | None = None) -> dict[str, Any]:
        return await call(ctx, "work_item_find", {"work_item": work_item})

    @server.tool(description=MCP_DESCRIPTIONS["work_item_list"])
    async def work_item_list(
        project_id: str = "",
        state: str = "",
        assignee: str = "",
        mine: bool = False,
        issue_type: str = "",
        source_type: str = "",
        limit: int = 25,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "work_item_list",
            {
                "project_id": project_id,
                "state": state,
                "assignee": assignee,
                "mine": mine,
                "issue_type": issue_type,
                "source_type": source_type,
                "limit": limit,
            },
        )


def _register_item_record_tools(server: Any, call: Any) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["work_item_create"])
    async def work_item_create(
        project_id: str,
        title: str,
        description: str = "",
        issue_type: str = "task",
        epic_key: str = "",
        labels: list[str] | None = None,
        priority: str = "normal",
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "work_item_create",
            {
                "project_id": project_id,
                "title": title,
                "description": description,
                "issue_type": issue_type,
                "epic_key": epic_key,
                "labels": labels or [],
                "priority": priority,
            },
        )

    @server.tool(description=MCP_DESCRIPTIONS["work_item_context"])
    async def work_item_context(
        work_item: str, include_session_digests: bool = True, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "work_item_context",
            {"work_item": work_item, "include_session_digests": include_session_digests},
        )


def _register_item_progress_tools(server: Any, call: Any) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["work_item_link_session"])
    async def work_item_link_session(
        work_item: str, client_session_id: str, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "work_item_link_session",
            {"work_item": work_item, "client_session_id": client_session_id},
        )

    @server.tool(description=MCP_DESCRIPTIONS["work_item_note"])
    async def work_item_note(
        work_item: str, note: str, claim_epoch: int | None = None, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(ctx, "work_item_note", {"work_item": work_item, "note": note, "claim_epoch": claim_epoch})

    @server.tool(description=MCP_DESCRIPTIONS["change_units_plan"])
    async def change_units_plan(
        work_item: str, units: list[dict[str, Any]], claim_epoch: int | None = None, ctx: Context | None = None
    ) -> dict[str, Any]:
        return await call(
            ctx, "change_units_plan", {"work_item": work_item, "units": units, "claim_epoch": claim_epoch}
        )


def _register_change_plan_tools(server: Any, call: Any) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["change_plan_generate"])
    async def change_plan_generate(
        work_item: str,
        payload: dict[str, Any] | None = None,
        claim_epoch: int | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "change_plan_generate",
            {"work_item": work_item, "payload": payload or {}, "claim_epoch": claim_epoch},
        )

    @server.tool(description=MCP_DESCRIPTIONS["change_plan_decide"])
    async def change_plan_decide(
        change_plan_id: str,
        action: str,
        reason: str = "",
        human_verified_criteria: list[str] | None = None,
        claim_epoch: int | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "change_plan_decide",
            {
                "change_plan_id": change_plan_id,
                "action": action,
                "reason": reason,
                "human_verified_criteria": human_verified_criteria or [],
                "claim_epoch": claim_epoch,
            },
        )


def _register_delivery_tools(server: Any, call: Any) -> None:
    @server.tool(description=MCP_DESCRIPTIONS["work_item_redeclare"])
    async def work_item_redeclare(work_item: str, reason: str, ctx: Context | None = None) -> dict[str, Any]:
        return await call(ctx, "work_item_redeclare", {"work_item": work_item, "reason": reason})

    @server.tool(description=MCP_DESCRIPTIONS["coding_agent_start"])
    async def coding_agent_start(
        work_item: str,
        change_unit_ids: list[str] | None = None,
        restart_from_scratch: bool = False,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "coding_agent_start",
            {
                "work_item": work_item,
                "change_unit_ids": change_unit_ids or [],
                "restart_from_scratch": restart_from_scratch,
            },
        )

    @server.tool(description=MCP_DESCRIPTIONS["work_item_transition"])
    async def work_item_transition(
        work_item: str,
        to_state: str,
        reason: str = "",
        workflow_id: str = "",
        claim_epoch: int | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "work_item_transition",
            {"work_item": work_item, "to_state": to_state, "reason": reason, "workflow_id": workflow_id,
             "claim_epoch": claim_epoch},
        )

    @server.tool(description=MCP_DESCRIPTIONS["coding_observability"])
    async def coding_observability(work_item: str, ctx: Context | None = None) -> dict[str, Any]:
        return await call(ctx, "coding_observability", {"work_item": work_item})
