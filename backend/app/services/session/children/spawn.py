"""Create a parent session's children and start them on the server runner pool (``slots.start_queued``): a call
answers ``started`` only when a child runs or waits for its turn."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Session
from ...session_contracts.child_limits import (
    CHILD_TASK_KEY,
    MAX_DEPTH,
    MAX_PARALLEL_CEILING,
    ORIGIN_CHILD,
    STATE_QUEUED,
    STATE_RUNNING,
    TRIGGER_CHILD,
    budget_bounds,
    max_parallel,
    max_total,
)
from ...session_contracts.child_tasks import child_task, children_of, task_state
from .slots import locked_parent, start_queued, workspace_config
from .tasks import ChildTask


def _refusal(state: str, reason: str, message: str) -> dict[str, Any]:
    return {"state": state, "reason": reason, "message": message}


def _budgets(tasks: list[ChildTask], default: Decimal | None,
             maximum: Decimal | None) -> list[Decimal | None] | dict[str, Any]:
    # A set maximum is also the budget of a task that names none: leaving the field out never escapes the cap.
    budgets = [task.budget_usd or default or maximum for task in tasks]
    for index, budget in enumerate(budgets):
        if maximum is not None and budget is not None and budget > maximum:
            return _refusal("needs_clarification", "budget_over_limit",
                            f"Task {index + 1} asks for {budget} USD; the Workspace allows at most {maximum} USD per "
                            "child session (children.max_budget_usd).")
    return budgets


def _new_child(parent: Session, task: ChildTask, index: int, budget: Decimal | None) -> Session:
    return Session(
        id=str(uuid.uuid4()), user_id=parent.user_id, project_id=parent.project_id, agent_type=parent.agent_type,
        status="active", origin=ORIGIN_CHILD, parent_session_id=parent.id,
        sub_agent_depth=(parent.sub_agent_depth or 0) + 1,
        metadata_={"title": task.title, "trigger": TRIGGER_CHILD,
                   CHILD_TASK_KEY: {"title": task.title, "prompt": task.prompt, "state": STATE_QUEUED,
                                    "index": index, "read_only": task.read_only,
                                    **({"budget_usd": str(budget)} if budget is not None else {}),
                                    **({"paths": list(task.paths)} if task.paths else {})}},
    )


def child_row(child: Session) -> dict[str, Any]:
    task = child_task(child) or {}
    row = {"session_id": child.id, "title": task.get("title"), "state": task.get("state")}
    return {**row, "reason": task["reason"]} if task.get("reason") else row


def _first_refusal(children: list[Session]) -> dict[str, Any]:
    reason = str((child_task(children[0]) or {}).get("reason") or "denied/child_not_started")
    from ...devices.chat_turn import REFUSAL_MESSAGES

    state, _, code = reason.partition("/")
    said = REFUSAL_MESSAGES.get(code)
    return _refusal(state, code or state, f"No child session could start: {said}" if said else
                    f"No child session could start ({reason}).")


async def start_children(db: AsyncSession, *, parent: Session, user_id: str,
                         tasks: list[ChildTask]) -> dict[str, Any]:
    parent = await locked_parent(db, parent.id) or parent
    if (parent.sub_agent_depth or 0) >= MAX_DEPTH:
        return _refusal("denied", "child_depth_limit", "A child session cannot start child sessions of its own.")
    config = await workspace_config(db, parent)
    limit, total, bounds = max_parallel(config), max_total(config), budget_bounds(config)
    if limit is None or total is None or bounds is None:
        return _refusal("needs_configuration", "children_config_invalid",
                        f"The Workspace's children settings are invalid: max_parallel 1 to {MAX_PARALLEL_CEILING}, "
                        "max_total at least 1, default_budget_usd and max_budget_usd positive amounts.")
    started_before = len(await children_of(db, parent.id))
    if started_before + len(tasks) > total:
        return _refusal("denied", "children_total_limit",
                        f"This session has started {started_before} child sessions; the Workspace allows {total} in "
                        f"all (children.max_total), so {len(tasks)} more cannot start.")
    budgets = _budgets(tasks, *bounds)
    if isinstance(budgets, dict):
        return budgets
    children = [_new_child(parent, task, index, budget) for index, (task, budget) in enumerate(zip(tasks, budgets))]
    db.add_all(children)
    await db.flush()
    await start_queued(db, parent.id, user_id=user_id)
    if not any(task_state(child) in (STATE_RUNNING, STATE_QUEUED) for child in children):
        refusal = _first_refusal(children)
        for child in children:  # a refused start leaves no job: nothing else refers to the child
            await db.delete(child)
        await db.flush()
        return refusal
    return {"state": "started", "max_parallel": limit, "children": [child_row(child) for child in children]}


__all__ = ["child_row", "start_children"]
