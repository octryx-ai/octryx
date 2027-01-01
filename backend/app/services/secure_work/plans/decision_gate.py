"""Apply the same decision rules to the locked plan for every entry point."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ....models import WorkChangePlan
from ..work_item_values import blank_to_none, string_list
from .acceptance_coverage import acceptance_coverage_blockers

PLAN_DECISIONS = {
    "approve": "approved",
    "reject": "rejected",
    "request_clarification": "needs_clarification",
}


def _validated_decision(
    plan: WorkChangePlan, payload: dict[str, Any], *, active_units: bool = False
) -> tuple[str, str | None, list[str], list[str]]:
    action = str(payload.get("action") or "").strip().lower()
    if action not in PLAN_DECISIONS:
        raise HTTPException(status_code=422, detail="action must be approve, reject, or request_clarification")
    if plan.status in {"approved", "rejected", "superseded"}:
        raise HTTPException(status_code=409, detail=f"Change Plan is already {plan.status}")
    reason = blank_to_none(payload.get("reason"))
    required_changes = string_list(payload.get("required_changes"))
    if action == "request_clarification" and not required_changes and not reason:
        raise HTTPException(status_code=422, detail="Clarification requests require a reason or required changes")
    human_verified_criteria = string_list(payload.get("human_verified_criteria"))
    if action == "approve":
        _refuse_unresolved_clarification(plan)
        evidence = dict(plan.evidence_json or {})
        kind = str(evidence.get("plan_type") or evidence.get("work_type") or "").strip().lower()
        coverage_blockers = acceptance_coverage_blockers(
            plan_type=kind,
            criteria=list(plan.acceptance_criteria_json or []),
            validation_plan=list(plan.validation_plan_json or []),
            has_change_units=bool(plan.change_units_json) or active_units or kind == "unknown",
            human_verified_ids=human_verified_criteria,
        )
        if coverage_blockers:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "acceptance_coverage_incomplete",
                    "message": "Approval blocked: acceptance criteria without enforceable validation commands.",
                    "blockers": coverage_blockers,
                },
            )
    return action, reason, required_changes, human_verified_criteria


def _refuse_unresolved_clarification(plan: WorkChangePlan) -> None:
    # Status and questions are checked separately: either one alone blocks, and no payload field overrides it.
    open_questions = [str(question) for question in plan.open_questions_json or [] if str(question or "").strip()]
    if plan.status != "needs_clarification" and not open_questions:
        return
    if open_questions:
        problem = f"has {len(open_questions)} open question(s)"
        remedy = "Answer them or generate a revised Change Plan"
    else:
        problem = "needs clarification"
        remedy = "Generate a revised Change Plan that addresses the requested changes"
    raise HTTPException(
        status_code=409,
        detail={
            "error": "clarification_unresolved",
            "message": f"Approval blocked: Change Plan version {plan.version} {problem}. "
            f"{remedy}, then approve the new version once it is ready for review.",
            "plan_status": plan.status,
            "open_questions": open_questions,
        },
    )
