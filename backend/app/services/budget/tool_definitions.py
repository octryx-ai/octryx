"""The tool definitions of a model call as part of the prompt its budget preflight measures."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...exceptions.base import OctryxError
from .accounting import _to_decimal
from .policy_scope import _get_limits_for_period, _list_applicable_policies
from .unpriced_guard import cost_cap_active


class RequestSizeUnknownError(OctryxError):
    # A capped call whose tool definitions cannot be measured, so no cap can be checked against it.
    pass


async def _size_cap_active(db: AsyncSession, *, user_id: str, project_id: str | None) -> bool:
    # The providers of the call are not known here, so a cap of any provider counts.
    policies = await _list_applicable_policies(db, user_id=user_id, project_id=project_id, provider_ids=None)
    if await cost_cap_active(db, project_id=project_id, policies=policies):
        return True
    return any(_to_decimal(_get_limits_for_period(policy)[1]) > 0 for policy in policies)


# Returns a new list for the estimate only; None means the size is unknown and no cost or token cap applies.
async def messages_with_tool_definitions(
    db: AsyncSession,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    *,
    user_id: str,
    project_id: str | None,
) -> list[dict[str, Any]] | None:
    if not tools:
        return messages
    try:
        # Strict on purpose: a stand-in for an unserializable value would hide its real size.
        definitions = json.dumps(tools, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        if await _size_cap_active(db, user_id=user_id, project_id=project_id):
            raise RequestSizeUnknownError("The size of the tool definitions is unknown.") from exc
        return None
    return [*messages, {"role": "system", "content": definitions}]


__all__ = ["RequestSizeUnknownError", "messages_with_tool_definitions"]
