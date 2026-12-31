"""Run an agent-chain template: sequential steps one by one, parallel groups together."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...models import AgentChainRun, AgentChainTemplate, User
from ...time_utils import utc_now
from ..error_facts import error_type
from .runs import advance_run, drain, fail_run, start_run
from .serialization import _serialize_run
from .step_input import _extract_step_output, _format_step_input
from .steps import _default_run_agent, _run_chain_step_isolated, run_step
from .templates import _get_template_or_404


@dataclass(frozen=True)
class _ChainScope:
    db: AsyncSession
    template: AgentChainTemplate
    chain_run: AgentChainRun
    current_user: User
    parent_session_id: str | None
    session_factory: async_sessionmaker[AsyncSession] | None
    run_agent_fn: Any


async def _branch(scope, step, prompt, result, isolated):
    kwargs = dict(step=step, prompt=prompt, result=result, parent_session_id=scope.parent_session_id,
                  run_agent_fn=scope.run_agent_fn)
    try:
        if isolated:
            await _run_chain_step_isolated(
                scope.session_factory, template_id=scope.template.id, chain_run_id=scope.chain_run.id,
                current_user_id=scope.current_user.id, **kwargs,
            )
        else:
            await run_step(scope.db, template=scope.template, chain_run=scope.chain_run,
                           current_user=scope.current_user, **kwargs)
    except asyncio.CancelledError:
        result["status"] = "cancelled"
        raise
    except Exception as exc:
        result["status"] = "unknown" if isinstance(exc, OperationalError) and result["dispatched"] else "failed"
        result["error_type"] = error_type(exc)
        raise


def _record_output(context, step, output):
    step_id = output["step_id"]
    context[f"step_{step_id}_content"] = output.get("content")
    context[f"step_{step_id}_session_id"] = output.get("session_id")
    mapped_key, mapped_value = _extract_step_output(step, output)
    if mapped_key:
        context[mapped_key] = mapped_value


def _collect_parallel_group(steps: list[Any], index: int, group_name: str) -> tuple[list[dict[str, Any]], int]:
    group_steps: list[dict[str, Any]] = []
    while index < len(steps):
        candidate = dict(steps[index] or {})
        candidate_group = str(candidate.get("parallel_group") or "").strip()
        if candidate.get("execution_mode") != "parallel" or candidate_group != group_name:
            break
        group_steps.append(candidate)
        index += 1
    return group_steps, index


async def _run_parallel_group(scope, branches):
    tasks = [asyncio.create_task(_branch(scope, step, prompt, result, True))
             for step, prompt, result in branches]
    group = asyncio.gather(*tasks)
    try:
        await asyncio.shield(group)
    except (Exception, asyncio.CancelledError):
        # A child may cancel itself. Drain every sibling before publishing a terminal state.
        for task in tasks:
            if not task.done() and not task.cancelling():
                task.cancel()
        await drain(asyncio.gather(group, *tasks, return_exceptions=True))
        raise


async def _run_all_steps(scope, steps, context, step_results):
    index = 0
    while index < len(steps):
        step = dict(steps[index] or {})
        name = str(step.get("parallel_group") or "").strip()
        parallel = bool(name) and step.get("execution_mode") == "parallel"
        if parallel:
            batch, index = _collect_parallel_group(steps, index, name)
        else:
            batch, index = [step], index + 1
        branches = []
        for item in batch:
            result = {"step_id": item["id"], "name": item["name"], "agent_type": item["agent_type"],
                      "thinking_level": item.get("thinking_level"), "session_id": str(uuid.uuid4()),
                      "status": "pending", "dispatched": False}
            branches.append((item, _format_step_input(item, context), result))
            step_results.append(result)
        await advance_run(scope.db, scope.chain_run, step_results=[dict(row) for row in step_results])
        if parallel and scope.session_factory is not None:
            await _run_parallel_group(scope, branches)
        else:
            for item, prompt, result in branches:
                await _branch(scope, item, prompt, result, False)
        for item, _, output in branches:
            _record_output(context, item, output)


async def _complete_chain_run(
    db: AsyncSession, chain_run: AgentChainRun, context: dict[str, Any], step_results: list[dict[str, Any]]
) -> dict[str, Any]:
    output_payload = {
        key: value
        for key, value in context.items()
        if key not in {"parent_session_id", "project_id"} and not key.startswith("step_")
    }
    await advance_run(db, chain_run, status="completed", step_results=step_results, output_payload=output_payload,
                      completed_at=utc_now())
    await db.refresh(chain_run)
    return _serialize_run(chain_run)


async def execute_agent_chain(
    db: AsyncSession,
    *,
    template_id: str,
    current_user: User,
    input_payload: dict[str, Any] | None = None,
    parent_session_id: str | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    run_agent_fn: Any = _default_run_agent,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    template = await _get_template_or_404(db, template_id)
    if not template.is_active:
        raise HTTPException(status_code=400, detail="Agent chain template is inactive")
    reservation = asyncio.create_task(start_run(
        db, template, current_user, dict(input_payload or {}), parent_session_id, idempotency_key,
    ))
    try:
        chain_run, created = await asyncio.shield(reservation)
    except asyncio.CancelledError as exc:
        chain_run, created = await drain(reservation)
        if created:
            await drain(asyncio.create_task(fail_run(db, chain_run.id, exc, [])))
        raise
    if not created:
        return _serialize_run(chain_run)
    run_id = chain_run.id

    context: dict[str, Any] = {
        "initial_input": dict(input_payload or {}),
        "project_id": template.project_id or "",
        "parent_session_id": parent_session_id or "",
        **dict(input_payload or {}),
    }
    step_results: list[dict[str, Any]] = []
    steps = list(template.steps_json or [])
    scope = _ChainScope(
        db=db,
        template=template,
        chain_run=chain_run,
        current_user=current_user,
        parent_session_id=parent_session_id,
        session_factory=session_factory,
        run_agent_fn=run_agent_fn,
    )

    try:
        await _run_all_steps(scope, steps, context, step_results)
        return await _complete_chain_run(db, chain_run, context, step_results)
    except (Exception, asyncio.CancelledError) as exc:
        await drain(asyncio.create_task(fail_run(db, run_id, exc, step_results)))
        raise
