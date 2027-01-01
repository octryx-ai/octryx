"""Admit a chat write by the request's confirmed write plan, or say what the model has to propose first."""

from __future__ import annotations

from typing import Any

from ...ai_marker_lines import with_markers, without_markers
from ..change_preview import record_approval_ref
from ..run_capability.chat_write_plan import (
    CODE_AMENDMENT_REQUIRED,
    CODE_PLAN_REQUIRED,
    PROPOSE_WRITE_PLAN,
    active_plan,
    plan_call_mark,
    plan_session,
    trusted_skips_plan,
    uncovered,
)
from ..secret_masking import real_fields, restore_masked_values
from .previews import write_connection_label
from .write_plan_match import PlanMatch, match_plan_write


async def trusted_for_chat(db: Any, user_id: str | None, workspace_id: str | None) -> bool:
    if db is None or not user_id or not workspace_id:
        return False
    try:
        from ..work_role_model.effective import effective_permission

        return bool(getattr(await effective_permission(db, user_id, workspace_id), "trusted", False))
    except Exception:  # noqa: BLE001 - an unreadable role model never grants trust
        return False


def _plan_refusal(tool_name: str, params: dict[str, Any], plan: dict[str, Any] | None,
                  reasons: list[str]) -> dict[str, Any]:
    plan_write = {"tool": tool_name, "fields": dict(params or {})}
    if plan is None:
        return {"error": ("Propose the plan first: call propose_write_plan once with every write this request needs "
                          "(tool and fields; this write is in plan_write). The person confirms the plan once, then "
                          "these writes run without asking again."),
                "code": CODE_PLAN_REQUIRED, "next_tool": PROPOSE_WRITE_PLAN, "plan_write": plan_write,
                "blocked_by": "tool_approval_gate", "tool_name": tool_name}
    return {"error": (f"This write is outside the confirmed plan ({', '.join(reasons)}). Amend the plan: call "
                      "propose_write_plan with just this write (plan_write); the person confirms the amendment once."),
            "code": CODE_AMENDMENT_REQUIRED, "next_tool": PROPOSE_WRITE_PLAN, "plan_write": plan_write,
            "outside_scope": reasons, "plan_id": plan.get("plan_id"), "blocked_by": "tool_approval_gate",
            "tool_name": tool_name}


def _with_real_fields(plan: dict[str, Any] | None, tool_name: str, params: dict[str, Any]) -> dict[str, Any] | None:
    if plan is None:
        return None
    writes = []
    for write in plan.get("writes") or []:
        if str(write.get("tool") or "") == tool_name:
            restore_masked_values(params, write)
        writes.append({**write, "fields": real_fields(write)})
    return {**plan, "writes": writes}


def _record_admission(tool_name: str, params: dict[str, Any], match: PlanMatch, context: Any) -> None:
    admitted = getattr(context, "chat_write_plan_calls", None)
    if not isinstance(admitted, set):
        return
    mark = plan_call_mark(tool_name, params)
    admitted.add(mark)
    filled = getattr(context, "chat_write_plan_filled", None)
    if match.filled and isinstance(filled, dict):
        filled[mark] = dict(match.filled)


async def plan_decision(tool_name: str, params: dict[str, Any], context: Any) -> dict[str, Any] | None:
    session = await plan_session(getattr(context, "db", None), getattr(context, "session_id", None))
    workspace_id = getattr(session, "project_id", None) or next(iter(getattr(context, "project_ids", None) or []),
                                                                None)
    if trusted_skips_plan(tool_name) and await trusted_for_chat(context.db, context.user_id, workspace_id):
        return None
    # The plan was confirmed without the agent marker line; it is matched without it and kept on the write.
    clean, lines = without_markers(params)
    plan = active_plan(getattr(session, "metadata_", None) if session is not None else None)
    plan = _with_real_fields(plan, tool_name, clean)
    params.update(with_markers(clean, lines))  # a masked value passed back runs with the real one
    reasons = uncovered(plan, tool_name, clean, write_connection_label(tool_name, clean, context.project_config))
    if plan is None or reasons:
        return _plan_refusal(tool_name, clean, plan, reasons)
    match = match_plan_write(plan, tool_name, clean)
    if match.refusal is not None:
        return match.refusal
    if match.filled:
        # In place: the registry dispatches this very dict, so the write runs with the confirmed fields.
        params.clear()
        params.update(with_markers(match.fields, lines))
    _record_admission(tool_name, params, match, context)
    # A tool that audits its writes (custom REST) names the plan that admitted this one.
    record_approval_ref(context, tool_name, params, write_plan_id=plan.get("plan_id"))
    return None


__all__ = ["plan_decision", "trusted_for_chat"]
