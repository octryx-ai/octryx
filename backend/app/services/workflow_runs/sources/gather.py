"""A flow's Gather step: one source, one query, no model. The normalized items are kept on the run for the steps
after it (the run contract shows them to a Compose phase); a refused source fails the step with its reason."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ...project.service import get_project_config
from ..graph import FAILED, SUCCEEDED, PhasedNode
from ..platform.dispatch import ToolOutcome
from .binding import bound_settings
from .contract import SourceContractError, SourceRequest, list_items, source_admits, source_is_external

GATHERED_KEY = "gathered"


async def gather(db: AsyncSession, run: WorkflowRun, params: dict[str, Any],
                 node: PhasedNode | None) -> tuple[ToolOutcome, str]:
    source = str(params.get("source") or "").strip()
    try:
        settings = await bound_settings(db, run.project_id, source)
        source_admits(source, await get_project_config(run.project_id, db), settings)
        answer = await list_items(db, source, SourceRequest(run.project_id, dict(params.get("query") or {}), run,
                                                            settings))
    except SourceContractError as error:
        return ToolOutcome(FAILED, {"source": source, "code": error.code}, str(error)), FAILED
    step = node.id if node is not None else source
    # An external source's items are all external; an internal one can still carry some (a service desk's Work items).
    external = source_is_external(source)
    items = [{**item, "external": external or item["external"]} for item in answer["items"]]
    entry = {"source": source, "title": node.title if node is not None else source, "items": items,
             "next_cursor": answer["next_cursor"], "external": any(item["external"] for item in items) or external}
    run.context = {**dict(run.context or {}),
                   GATHERED_KEY: {**dict(dict(run.context or {}).get(GATHERED_KEY) or {}), step: entry}}
    return ToolOutcome(SUCCEEDED, {"source": source, "count": len(answer["items"])}, ""), SUCCEEDED


def gathered_view(run: WorkflowRun) -> dict[str, Any]:
    return dict(dict(run.context or {}).get(GATHERED_KEY) or {})


__all__ = ["GATHERED_KEY", "gather", "gathered_view"]
