"""One agent-chain step: a sub-session whose runner turn runs the step, with SQLite lock retries."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...models import AgentChainRun, AgentChainTemplate, Session, User
from ..run_capability.worker_profiles import worker_session_capability_metadata


async def _default_run_agent(*, session_id: str, user_message: str, user_id: str, db: AsyncSession,
                             **_unused: Any) -> AsyncIterator[Any]:
    # The step is a runner turn in its sub-session; its answer is the step's content.
    from ..devices.agent_runtime import runner_turn

    turn = await runner_turn(db, user_id=user_id, prompt=user_message, session_id=session_id)
    yield SimpleNamespace(role="assistant", content=turn.answer)


def _sub_session(
    *,
    template: AgentChainTemplate,
    chain_run: AgentChainRun,
    current_user: User,
    step: dict[str, Any],
    parent_session_id: str | None,
    session_id: str,
) -> Session:
    return Session(
        id=session_id,
        user_id=current_user.id,
        project_id=template.project_id,
        agent_type=step["agent_type"],
        status="active",
        origin="sub_agent",
        metadata_={
            "title": f"Agent Chain: {template.name} / {step['name']}",
            "trigger": "agent_chain",
            "agent_chain_template_id": template.id,
            "agent_chain_run_id": chain_run.id,
            "agent_chain_step_id": step["id"],
            "agent_chain_operation_id": session_id,
            **worker_session_capability_metadata("agent_chain_step"),
        },
        parent_session_id=parent_session_id,
        sub_agent_depth=1 if parent_session_id else 0,
    )


def _final_content(events: list[Any]) -> str | None:
    return next(
        (
            event.content
            for event in reversed(events)
            if getattr(event, "role", None) == "assistant" and getattr(event, "content", None)
        ),
        None,
    )


async def _prepare_session(db, template, chain_run, current_user, step, parent_session_id, session_id):
    # Retry only before dispatch. The same primary key identifies an ambiguously committed session.
    for attempt in range(5):
        try:
            if attempt and await db.get(Session, session_id) is not None:
                return
            db.add(_sub_session(template=template, chain_run=chain_run, current_user=current_user, step=step,
                                parent_session_id=parent_session_id, session_id=session_id))
            await db.commit()
            return
        except OperationalError as exc:
            await db.rollback()
            if db.get_bind().dialect.name != "sqlite" or "database is locked" not in str(exc).lower() or attempt == 4:
                raise
            await asyncio.sleep(0.05 * (attempt + 1))
            await db.refresh(template)
            await db.refresh(chain_run)
            await db.refresh(current_user)


async def run_step(db, *, template, chain_run, current_user, step, prompt, parent_session_id, run_agent_fn, result):
    session_id = result["session_id"]
    await _prepare_session(db, template, chain_run, current_user, step, parent_session_id, session_id)
    result["dispatched"] = True
    events = []
    async for event in run_agent_fn(
        session_id=session_id, user_message=prompt, user_id=current_user.id, project_id=template.project_id,
        agent_type=step["agent_type"], db=db, thinking_level=step.get("thinking_level"),
        parent_session_id=parent_session_id, sub_agent_depth=1 if parent_session_id else 0,
    ):
        events.append(event)
    content = _final_content(events)
    if content is None:
        raise RuntimeError("Agent chain step returned no assistant content")
    session = await db.get(Session, session_id)
    result.update(status="completed", prompt=prompt, content=content,
                  session_status=session.status if session is not None else None)


async def _run_chain_step_isolated(
    session_factory: async_sessionmaker[AsyncSession], *, template_id: str, chain_run_id: str,
    current_user_id: str, **kwargs: Any,
) -> None:
    async with session_factory() as db:
        template = await db.get(AgentChainTemplate, template_id)
        chain_run = await db.get(AgentChainRun, chain_run_id)
        current_user = await db.get(User, current_user_id)
        if template is None or chain_run is None or current_user is None:
            raise RuntimeError("Agent chain step execution lost required state")
        await run_step(db, template=template, chain_run=chain_run, current_user=current_user, **kwargs)
