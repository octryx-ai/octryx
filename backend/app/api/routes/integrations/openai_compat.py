"""An OpenAI-compatible endpoint: chat completions against an agent or a workflow of the key's Workspace."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import Session, User
from ....services.auth import get_current_user
from ....services.data_access import background_viewer, reading_as
from ....services.knowledge.turn_captures import capture_completed_turn
from ....services.workspace_integrations.invocations.openai_compat import (
    answer_text,
    chunk,
    completion,
    offered_models,
    openai_error,
    prompt_of,
    request_refusal,
    target_of,
)
from ....services.workspace_integrations.invocations.polling import look, snapshot
from ....services.workspace_integrations.invocations.service import create_invocation, readable_invocation
from ....services.workspace_integrations.invocations.states import DENIED, NEEDS_CONFIGURATION, SUCCEEDED, TERMINAL

router = APIRouter(prefix="/api/v1/openai/v1", tags=["openai-compatible"])
THREAD_HEADER = "x-octryx-thread"
# The OpenAI client retries a connection error, a timeout and a 5xx (a proxy's 504 during the wait too): with this
# header a retry returns the same invocation instead of starting the work again.
IDEMPOTENCY_HEADERS = ("idempotency-key", "x-octryx-idempotency-key")
WAIT_SECONDS = 120.0
POLL_SECONDS = 1.0
KEEPALIVE_SECONDS = 10.0
# The OpenAI client retries 408, 409, 429 and 5xx: an answer that is not ready, or a failed run, uses statuses it
# does not retry, so the platform's own answers never make it start the work again.
_STATUS = {DENIED: 403, NEEDS_CONFIGURATION: 422}
_NOT_READY_STATUS = 424


def _workspace(request: Request) -> str | None:
    return getattr(request.state, "api_key_project_id", None) or None


def _workspace_required() -> JSONResponse:
    return openai_error(400, "workspace_bound_key_required",
                        "Use an integration key or a key bound to one Workspace; its agents and workflows are the "
                        "models.")


@router.get("/models")
async def list_models(request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    workspace_id = _workspace(request)
    if workspace_id is None:
        return _workspace_required()
    return {"object": "list", "data": await offered_models(db, user, workspace_id)}


def _final_answer(invocation: SimpleNamespace, model: str) -> JSONResponse:
    extra = {"invocation_id": invocation.id, "status_url": f"/api/v1/invocations/{invocation.id}"}
    thread = (invocation.result or {}).get("session_id") or invocation.session_id
    headers = {THREAD_HEADER: str(thread)} if thread else {}
    if invocation.status == SUCCEEDED:
        return JSONResponse(completion(invocation.id, model, answer_text(invocation.result)), headers=headers)
    reason = invocation.reason or {}
    if invocation.status in TERMINAL or invocation.status == NEEDS_CONFIGURATION:
        status = _STATUS.get(invocation.status, _NOT_READY_STATUS)
        return openai_error(status, str(reason.get("code") or f"invocation_{invocation.status}"),
                            str(reason.get("message") or invocation.status), **extra)
    return openai_error(_NOT_READY_STATUS, "invocation_pending",
                        f"The {invocation.target_kind} is {invocation.status}; follow it at the status URL.", **extra)


async def _thread(db: AsyncSession, user: User, workspace_id: str, thread_id: str | None) -> str | None:
    if not thread_id:
        return None
    session = await db.get(Session, thread_id)
    if session is None or session.user_id != user.id or session.project_id != workspace_id:
        raise HTTPException(status_code=404, detail={"code": "thread_not_found", "message": "Unknown thread."})
    return session.id


async def _settled(user_id: str, first: SimpleNamespace) -> SimpleNamespace:
    invocation, waited = first, 0.0
    while _open(invocation) and waited < WAIT_SECONDS:
        await asyncio.sleep(POLL_SECONDS)
        waited += POLL_SECONDS
        invocation = await look(user_id, first.id) or invocation
    return invocation


def _open(invocation) -> bool:
    return invocation.status not in TERMINAL and invocation.status != NEEDS_CONFIGURATION


async def _stream(first: SimpleNamespace, user_id: str, model: str, viewer) -> AsyncIterator[str]:
    yield chunk(first.id, model, {"role": "assistant"})
    invocation, waited, quiet = first, 0.0, 0.0
    with reading_as(viewer):
        while _open(invocation) and waited < WAIT_SECONDS:
            await asyncio.sleep(POLL_SECONDS)
            waited += POLL_SECONDS
            quiet += POLL_SECONDS
            invocation = await look(user_id, first.id) or invocation
            if quiet >= KEEPALIVE_SECONDS:
                quiet = 0.0
                yield ": keep-alive\n\n"
    if invocation.status == SUCCEEDED:
        yield chunk(first.id, model, {"content": answer_text(invocation.result)})
        yield chunk(first.id, model, {}, finish="stop")
    else:
        yield f"data: {_final_answer(invocation, model).body.decode()}\n\n"
    yield "data: [DONE]\n\n"


def _idempotency_key(request: Request) -> str | None:
    value = next((request.headers[name] for name in IDEMPOTENCY_HEADERS if request.headers.get(name)), "")
    return value.strip()[:120] or None


def _key_scopes(request: Request) -> list[str] | None:
    return list(request.state.api_key_scopes or []) if hasattr(request.state, "api_key_id") else None


@router.post("/chat/completions")
async def chat_completions(request: Request, body: dict[str, Any] = Body(...),
                           user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    workspace_id = _workspace(request)
    if workspace_id is None:
        return _workspace_required()
    if (refused := request_refusal(body)) is not None:
        return refused
    target, model = target_of(body["model"]), str(body["model"])
    try:
        thread = await _thread(db, user, workspace_id, request.headers.get(THREAD_HEADER))
        if thread and target.kind != "agent":
            return openai_error(400, "thread_needs_agent", "Only an agent continues a thread.")
        invocation, _created = await create_invocation(
            db, user, workspace_id, kind=target.kind, key=target.key,
            raw_input={"prompt": prompt_of(body["messages"], in_thread=bool(thread))},
            idempotency_key=_idempotency_key(request), callback_url=None, key_scopes=_key_scopes(request),
            api_key_id=getattr(request.state, "api_key_id", None), thread_id=thread,
            on_turn_completed=capture_completed_turn)
    except HTTPException as error:
        detail = error.detail if isinstance(error.detail, dict) else {"message": str(error.detail)}
        return openai_error(error.status_code, str(detail.get("code") or "request_refused"),
                            str(detail.get("message") or "The request was refused."))
    first = snapshot(await readable_invocation(db, user, invocation.id))
    await db.commit()  # the request's connection goes back to the pool before any waiting
    if body.get("stream"):
        return StreamingResponse(_stream(first, user.id, model, background_viewer()),
                                 media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    return _final_answer(await _settled(user.id, first), model)
