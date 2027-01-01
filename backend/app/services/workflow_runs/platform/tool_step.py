"""A configurable tool step: a read may be repeated, a write is sent once."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ..graph import PhasedNode
from ..records import WorkflowRunError
from . import catalog
from .dispatch import FAILED, ToolOutcome, class_of_exception
from .external_writes import TOOL_STEP_PREFIX, send_once
from .write_repeatability import SENT_ONCE, repeatability

Dispatch = Callable[..., Awaitable[ToolOutcome]]


def tool_step_slot(run: WorkflowRun, node: PhasedNode, tool: str, arguments: dict[str, Any]) -> str:
    # The arguments may carry a secret: only their digest is stored. No run id, so a later run names the same write.
    scope = [run.project_id, tool, arguments]
    digest = hashlib.sha256(json.dumps(scope, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    return f"{TOOL_STEP_PREFIX}{node.id}:{digest[:32]}"


async def _no_lookup(_ref: str) -> None:
    return None  # an arbitrary target cannot be asked for the write: only a person settles it


async def run_tool_step(db: AsyncSession, run: WorkflowRun, node: PhasedNode, *, tool: str,
                        arguments: dict[str, Any], dispatch: Dispatch) -> ToolOutcome:
    capability_class = catalog.action_class(node.config)

    async def call() -> ToolOutcome:
        # A free tool step still needs the project's explicit allow for a high-risk tool; only typed catalog actions
        # are allowed by the published workflow.
        return await dispatch(db, run, tool, arguments, capability_class=capability_class, typed_action=False)

    async def send(_ref: str) -> ToolOutcome:
        try:
            return await call()
        except WorkflowRunError:
            raise
        except Exception as error:  # noqa: BLE001 - it may have been sent: settled as uncertain, never as failed
            return ToolOutcome(FAILED, {}, type(error).__name__, failure_class=class_of_exception(error))

    if await repeatability(db, run.project_id, tool, arguments, capability_class) not in SENT_ONCE:
        return await call()
    return await send_once(db, run, slot=tool_step_slot(run, node, tool, arguments), send=send, lookup=_no_lookup)


__all__ = ["run_tool_step", "tool_step_slot"]
