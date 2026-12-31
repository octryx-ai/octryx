"""Reserve a chain request once and settle its runner jobs before publishing failure."""

from __future__ import annotations

import asyncio
import json
import uuid

import anyio
from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError, OperationalError

from ...models import AgentChainRun
from ..devices.agent_runtime import stop_session_jobs
from ..error_facts import error_text
from ..runtime_ownership.process_identity import current_process_id

STOP_POLLS = 8


def _replay(existing, identity, payload):
    if (existing.started_by, existing.project_id, existing.template_id) != identity or (
        json.dumps(existing.input_payload, sort_keys=True) != json.dumps(payload, sort_keys=True)
    ):
        raise HTTPException(status_code=409, detail="Idempotency-Key conflicts with another request") from None
    return existing, False


async def start_run(db, template, user, payload, parent_id, key):
    if key is None:
        run_id = str(uuid.uuid4())
    else:
        if not key.strip() or len(key) > 200:
            raise HTTPException(status_code=422, detail="Invalid Idempotency-Key")
        scope = json.dumps(["agent-chain", user.id, template.project_id, template.id, parent_id, key])
        run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, scope))
    identity = (user.id, template.project_id, template.id)
    if key is not None:
        existing = await db.get(AgentChainRun, run_id, populate_existing=True)
        if existing is not None:
            return _replay(existing, identity, payload)
    run = AgentChainRun(id=run_id, template_id=template.id, project_id=template.project_id, started_by=user.id,
                        status="running", input_payload=payload, output_payload={}, step_results=[],
                        owner_process_id=current_process_id())
    db.add(run)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await db.get(AgentChainRun, run_id, populate_existing=True)
        if key is None or existing is None:
            raise
        if user in db:
            await db.refresh(user)
        return _replay(existing, identity, payload)
    return run, True


async def advance_run(db, run, **values):
    # Recovery may have taken the run over while this process looked dead: then nothing more starts or completes here.
    moved = await db.execute(update(AgentChainRun).where(AgentChainRun.id == run.id, AgentChainRun.status == "running")
                             .values(**values).execution_options(synchronize_session=False))
    if moved.rowcount != 1:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Agent chain run was interrupted")
    await db.commit()


async def drain(task):
    # Keep a strong reference and wait through repeated cancellation, including ASGI cancel scopes.
    with anyio.CancelScope(shield=True):
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
    return task.result()


async def fail_run(db, run_id, exc, results):
    for attempt in range(5):
        try:
            await _record_failure(db, run_id, exc, results)
            return
        except OperationalError as error:
            await db.rollback()
            if db.get_bind().dialect.name != "sqlite" or "database is locked" not in str(error).lower() or attempt == 4:
                raise
            await asyncio.sleep(0.05 * (attempt + 1))


async def _record_failure(db, run_id, exc, results):
    await db.rollback()
    run = await db.get(AgentChainRun, run_id, populate_existing=True, with_for_update=True)
    if run is None or run.status != "running":
        return
    for row in results:
        if row["status"] == "pending":
            row["status"] = "not_started"
    cancelled = isinstance(exc, asyncio.CancelledError)
    run.error = error_text("agent_chain_cancelled" if cancelled else "agent_chain_run_failed", exc)
    run.status = "stopping"
    run.step_results = [dict(row) for row in results]
    for row in results:
        if row["dispatched"] and row["status"] != "completed":
            await stop_session_jobs(db, session_id=row["session_id"], actor_id=run.started_by)
    # The stop requests and stopping state must survive together. Late replies belong to the sweeper.
    await db.commit()
    for attempt in range(STOP_POLLS + 1):
        if attempt:
            await asyncio.sleep(0.25)
        run = await db.get(AgentChainRun, run_id, populate_existing=True, with_for_update=True)
        if run is None or run.status != "stopping":
            return
        settled = await run.settle_if_stopped(db)
        await db.commit()
        if settled:
            return
