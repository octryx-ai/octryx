"""Read a connector as the current workflow principal."""
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .contract import SourceContractError, SourceRequest

MAX_VALUE = 200


def query_kinds(query: dict[str, Any]) -> list[str]:
    kinds = query.get("kinds")
    return [str(kind) for kind in (kinds if isinstance(kinds, list) else [kinds]) if kind not in (None, "")]


async def connector_answer(db: AsyncSession, request: SourceRequest, tool: str,
                           arguments: dict[str, Any]) -> dict[str, Any]:
    from ..platform.dispatch import APPROVAL_PENDING, dispatch_as, dispatch_tool

    if request.run is not None:
        outcome = await dispatch_tool(db, request.run, tool, arguments, capability_class="read_only")
    elif request.requester is not None and request.workspace_id:
        outcome = await dispatch_as(db, user_id=request.requester.id, project_id=request.workspace_id, tool=tool,
                                    arguments=arguments, capability_class="read_only")
    else:
        raise SourceContractError("source_needs_run", "A connector source is read by a flow run or as a person.")
    if request.run is None and outcome.state == APPROVAL_PENDING:
        raise SourceContractError("source_needs_approval", "A source read outside a run cannot wait for an approval.")
    if not outcome.ok:
        raise SourceContractError("source_unavailable", f"The connector did not answer: {outcome.reason}"[:500])
    return outcome.result
