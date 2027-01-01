"""Invocations: another application starts a workflow, an Action or an agent turn with input, then follows it."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....services.auth import get_current_user
from ....services.data_access import background_viewer, reading_as
from ....services.knowledge.turn_captures import capture_completed_turn
from ....services.workspace_integrations.invocations.polling import look, snapshot
from ....services.workspace_integrations.invocations.service import (
    create_invocation,
    invocation_view,
    readable_invocation,
)
from ....services.workspace_integrations.invocations.states import TERMINAL

router = APIRouter(tags=["invocations"])
EVENT_POLL_SECONDS = 2.0
EVENT_KEEPALIVE_SECONDS = 15.0
EVENT_MAX_SECONDS = 600.0


class InvocationTarget(BaseModel):
    kind: Literal["workflow", "action", "agent"]
    key: str = Field(min_length=1, max_length=180)


class InvocationCreate(BaseModel):
    target: InvocationTarget
    input: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=120)
    callback: str | None = Field(default=None, max_length=1000)


def _key_scopes(request: Request) -> list[str] | None:
    return list(request.state.api_key_scopes or []) if hasattr(request.state, "api_key_id") else None


@router.post("/api/v1/workspaces/{workspace_id}/invocations", status_code=202)
async def post_invocation(workspace_id: str, body: InvocationCreate, request: Request, response: Response,
                          user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    invocation, created = await create_invocation(
        db, user, workspace_id, kind=body.target.kind, key=body.target.key, raw_input=body.input,
        idempotency_key=body.idempotency_key, callback_url=body.callback, key_scopes=_key_scopes(request),
        api_key_id=getattr(request.state, "api_key_id", None), on_turn_completed=capture_completed_turn)
    if not created:
        response.status_code = 200
    response.headers["Location"] = f"/api/v1/invocations/{invocation.id}"
    return invocation_view(invocation)


@router.get("/api/v1/invocations/{invocation_id}")
async def get_invocation(invocation_id: str, request: Request, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    return invocation_view(await readable_invocation(db, user, invocation_id, key_scopes=_key_scopes(request)))


def _moves(invocation) -> bool:
    # Only what it started can change its state: without a run, Action run or turn the first event is the last.
    return bool(invocation.workflow_run_id or invocation.task_run_id or invocation.device_job_id
                or invocation.session_id)


def _event(view: dict[str, Any]) -> str:
    return f"event: status\ndata: {json.dumps(view, default=str)}\n\n"


async def _events(user_id: str, first, viewer) -> AsyncIterator[str]:
    last = invocation_view(first)
    yield _event(last)
    invocation, waited, quiet = first, 0.0, 0.0
    with reading_as(viewer):
        while _moves(invocation) and last["status"] not in TERMINAL and waited < EVENT_MAX_SECONDS:
            await asyncio.sleep(EVENT_POLL_SECONDS)
            waited += EVENT_POLL_SECONDS
            quiet += EVENT_POLL_SECONDS
            invocation = await look(user_id, first.id)
            if invocation is None:
                break
            view = invocation_view(invocation)
            if view["status"] != last["status"] or view["result"] != last["result"]:
                last, quiet = view, 0.0
                yield _event(view)
            elif quiet >= EVENT_KEEPALIVE_SECONDS:
                quiet = 0.0
                yield ": keep-alive\n\n"


@router.get("/api/v1/invocations/{invocation_id}/events/stream")
async def get_invocation_events(invocation_id: str, request: Request, user: User = Depends(get_current_user),
                                db: AsyncSession = Depends(get_db)):
    first = snapshot(await readable_invocation(db, user, invocation_id, key_scopes=_key_scopes(request)))
    await db.commit()  # the request's connection goes back to the pool before the stream starts waiting
    # The stream outlives the request's own viewer; it keeps reading as the same caller.
    stream = _events(user.id, first, background_viewer())
    return StreamingResponse(stream, media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
