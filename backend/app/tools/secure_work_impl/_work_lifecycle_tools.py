"""The Octryx client's work-item lifecycle tools in the chat."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ..context import ToolContext
from ._work_item_tools import _chat_scope, _error, _require_db_and_user


def client_handlers(identity: Any) -> dict[str, Any]:
    from ...services.agent_board.claim_actions import work_claim_tool_handlers
    from ...services.agent_board.fencing import fenced_handlers
    from ...services.agent_board.handoff_actions import handoff_tool_handlers
    from ...services.agent_board.tool_handlers import board_tool_handlers
    from ...services.agent_presence.listing import AGENT_PRESENCE_TOOL_HANDLERS
    from ...services.secure_work.agent_actions.handlers import work_tool_handlers
    from ...services.workflow_runs.work_item_start import start_work_item_run

    return {
        **fenced_handlers(work_tool_handlers(start_work_item_run), identity=identity),
        **board_tool_handlers(identity=identity),
        **work_claim_tool_handlers(identity=identity),
        **handoff_tool_handlers(identity=identity),
        **AGENT_PRESENCE_TOOL_HANDLERS,
    }


class _ClientWorkTool:
    name = ""
    description = ""

    async def execute(self, params: dict, context: ToolContext) -> dict[str, Any]:
        from ...services.agent_board.identity import chat_session_identity

        try:
            db, user = await _require_db_and_user(context)
            scope = await _chat_scope(db, user, context)
            identity = chat_session_identity(user_id=user.id, session_id=context.session_id,
                                             project_ids=context.project_ids)
            handler = client_handlers(identity)[self.name]
            return await handler(db, user=user, scope=scope, arguments=dict(params))
        except HTTPException as exc:
            return _error(exc)


class WorkItemFindTool(_ClientWorkTool):
    name = "work_item_find"
    description = "Find a work item by source key or platform id."


class WorkItemListTool(_ClientWorkTool):
    name = "work_item_list"
    description = "List open work items to pick up."


class CodingObservabilityTool(_ClientWorkTool):
    name = "coding_observability"
    description = "Coding observability of a work item."


class WorkItemTransitionTool(_ClientWorkTool):
    name = "work_item_transition"
    description = "Transition a work item's lifecycle state."


class ChangeUnitsPlanTool(_ClientWorkTool):
    name = "change_units_plan"
    description = "Plan change units for a work item."


class ChangePlanGenerateTool(_ClientWorkTool):
    name = "change_plan_generate"
    description = "Generate a change plan from a work item's change units."


class ChangePlanDecideTool(_ClientWorkTool):
    name = "change_plan_decide"
    description = "Decide a change plan."


class WorkItemRedeclareTool(_ClientWorkTool):
    name = "work_item_redeclare"
    description = "Redeclare a work item after a declined pull request."


class CodingAgentStartTool(_ClientWorkTool):
    name = "coding_agent_start"
    description = "Start the governed coding agent for a work item's approved plan."


# ── Coordination between agents (gap B group 2): board, claims, handoffs, takeovers, presence ─────────────────
class BoardReadTool(_ClientWorkTool):
    name = "board_read"
    description = "Read the Workspace's agent message board."


class BoardPostTool(_ClientWorkTool):
    name = "board_post"
    description = "Post to the Workspace's agent message board."


class BoardAckTool(_ClientWorkTool):
    name = "board_ack"
    description = "Acknowledge board messages."


class WorkItemClaimTool(_ClientWorkTool):
    name = "work_item_claim"
    description = "Claim a work item for this chat session."


class WorkItemReleaseTool(_ClientWorkTool):
    name = "work_item_release"
    description = "Release this chat session's claim on a work item."


class WhoIsWorkingOnTool(_ClientWorkTool):
    name = "who_is_working_on"
    description = "Who is working on a work item or paths."


class AgentPresenceListTool(_ClientWorkTool):
    name = "agent_presence_list"
    description = "List the Workspace's governed coding-agent sessions."


class WorkItemHandoffReadTool(_ClientWorkTool):
    name = "work_item_handoff_read"
    description = "Read a work item's structured handoff."


class WorkItemHandoffWriteTool(_ClientWorkTool):
    name = "work_item_handoff_write"
    description = "Write the next version of a work item's handoff."


class WorkItemTakeoverRequestTool(_ClientWorkTool):
    name = "work_item_takeover_request"
    description = "Ask to take over a work item another agent holds."


class WorkItemTakeoverStatusTool(_ClientWorkTool):
    name = "work_item_takeover_status"
    description = "The status of a takeover request."


CLIENT_WORK_READ_TOOLS = (
    WorkItemFindTool,
    WorkItemListTool,
    CodingObservabilityTool,
    BoardReadTool,
    WhoIsWorkingOnTool,
    AgentPresenceListTool,
    WorkItemHandoffReadTool,
    WorkItemTakeoverStatusTool,
)
CLIENT_WORK_WRITE_TOOLS = (
    WorkItemTransitionTool,
    ChangeUnitsPlanTool,
    ChangePlanGenerateTool,
    ChangePlanDecideTool,
    WorkItemRedeclareTool,
    CodingAgentStartTool,
    BoardPostTool,
    BoardAckTool,
    WorkItemClaimTool,
    WorkItemReleaseTool,
    WorkItemHandoffWriteTool,
    WorkItemTakeoverRequestTool,
)

__all__ = [
    "CLIENT_WORK_READ_TOOLS",
    "CLIENT_WORK_WRITE_TOOLS",
    *(tool.__name__ for tool in (*CLIENT_WORK_READ_TOOLS, *CLIENT_WORK_WRITE_TOOLS)),
]
