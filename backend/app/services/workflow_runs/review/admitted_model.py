"""A tool-less platform call on the Workspace's admitted runtimes, under its caller's dispatch owner (a flow's
Compose, a flow from words); a model that is there but not cleared for the Workspace's data is named."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...content_security.handling import PLATFORM_RECORD_WITHOUT_WORKSPACE
from ...content_security.model_call_scope import call_scope
from ...model_catalog.not_cleared import refuse_not_cleared
from ...model_gateway.dispatch_admission import admit_runtimes_for_dispatch
from .model import ReviewModel, ReviewModelUnavailableError


async def admitted_review_model(db: AsyncSession, project_id: str | None, owner: str) -> ReviewModel:
    from ...workflow_routing.proposal_model import _workspace_runtimes

    runtimes = await _workspace_runtimes(db, project_id)
    admission = await admit_runtimes_for_dispatch(db, runtimes, project_ids=project_id, owner=owner)
    admitted = list(admission.dispatchable_runtimes()) if admission.allowed else []
    if not admitted:
        await refuse_not_cleared(db, admission, project_id)
        raise ReviewModelUnavailableError(str(admission.reason or "no_admitted_runtime"))
    return ReviewModel(admitted, scope=call_scope(project_id, without_workspace=PLATFORM_RECORD_WITHOUT_WORKSPACE))


__all__ = ["admitted_review_model"]
