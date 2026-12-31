"""Agent gateway: the launcher registers its per-session hook key."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....services.agent_gateway.hook_key import REASON_HOOK_KEY_ALREADY_REGISTERED, register_hook_key
from ....services.agent_gateway.identity import GatewayRefusal, resolve_gateway_identity
from ....services.gateway_actions.sessions import get_or_create_gateway_session
from ....services.gateway_contract.agent import STATE_DENIED
from ._agent_gateway_http import _bounded_json, _from_refusal, _refusal

router = APIRouter(prefix="/api/v1/agent-gateway/sessions", tags=["agent-gateway"])

MAX_HOOK_KEY_BODY_BYTES = 4 * 1024


@router.post("/hook-key")
async def register_session_hook_key(request: Request, db: AsyncSession = Depends(get_db)):
    identity = await resolve_gateway_identity(db, request.headers)
    if isinstance(identity, GatewayRefusal):
        return _from_refusal(identity)
    body = await _bounded_json(request, MAX_HOOK_KEY_BODY_BYTES)
    if isinstance(body, tuple):
        return _refusal(STATE_DENIED, *body)
    session = await get_or_create_gateway_session(db, identity)
    if isinstance(session, GatewayRefusal):
        return _from_refusal(session)
    refused = await register_hook_key(
        db, session=session, raw_key=body.get("hook_key"), raw_state_root=body.get("state_root")
    )
    if refused is not None:
        return _refusal(STATE_DENIED, refused, 409 if refused == REASON_HOOK_KEY_ALREADY_REGISTERED else 400)
    await db.commit()
    return {"state": "registered"}
