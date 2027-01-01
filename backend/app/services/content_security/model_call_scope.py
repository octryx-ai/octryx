"""The handling plan of a model call's scope (the scope itself: ``content_contract.model_call_scope``)."""

from __future__ import annotations

from ..content_contract.model_call_scope import (
    ModelCallScope,
    ModelCallScopeMissingError,
    bound_scope,
    call_scope,
    model_call_scope,
    platform_call,
    session_call,
    workspace_call,
)
from ..content_detection.vocabulary import NER_DETECTOR_IDS
from ..content_handling.plan import KIND_IDS, HandlingPlan
from ..content_handling.store import content_handling_isolated

REASON_HANDLING_CONFLICT = "content_handling_conflict"


class ContentHandlingConflictError(RuntimeError):
    pass


# Named-entity languages count only where such a kind acts: two Workspaces scanning different languages conflict.
def _handling(plan: HandlingPlan) -> tuple[str, tuple[tuple[str, str], ...], tuple[str, ...]]:
    languages = plan.ner_languages if plan.acting & NER_DETECTOR_IDS else ()
    actions = tuple((item.kind, item.action) for item in plan.items if item.kind in KIND_IDS)
    return plan.governance_alias or "", actions, languages


async def scope_plan(scope: ModelCallScope, surface: str) -> HandlingPlan:
    if scope.platform is not None:
        return await content_handling_isolated(scope.platform, surface)
    plans = [await content_handling_isolated(workspace_id, surface) for workspace_id in scope.workspace_ids]
    if len({_handling(plan) for plan in plans}) > 1:
        raise ContentHandlingConflictError(scope.workspace_ids)
    return plans[0]


__all__ = [
    "REASON_HANDLING_CONFLICT",
    "ContentHandlingConflictError",
    "ModelCallScope",
    "ModelCallScopeMissingError",
    "bound_scope",
    "call_scope",
    "model_call_scope",
    "platform_call",
    "scope_plan",
    "session_call",
    "workspace_call",
]
