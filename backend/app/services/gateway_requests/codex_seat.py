"""The Codex seat route: a seat session's Codex calls to ChatGPT with the person's own ChatGPT login."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..agent_gateway.allowance import parse_codex_allowance
from ..agent_gateway.engine_keys import ENGINE_CODEX, REASON_ENGINE_NOT_ALLOWED
from ..agent_gateway.engine_policy import effective_engine
from ..agent_gateway.identity import GatewayIdentity, GatewayRefusal
from ..agent_gateway.presence import record_allowance, touch_presence
from ..agent_gateway.seat_credential import REASON_SEAT_SESSION_EXPIRED, resolve_seat_identity
from ..agent_gateway.seat_policy import workspace_seat_decision
from ..agent_gateway.seat_policy_keys import REASON_SEAT_MODEL_NOT_ALLOWED
from ..content_routing.gateway_outcome import gateway_outcome, recorded
from ..content_security.enforcement_inbound import HEADER_OBLIGATION
from ..gateway_actions.sessions import find_gateway_session
from ..gateway_contract.agent import STATE_DENIED, STATE_NEEDS_CONFIGURATION, STATE_UNAUTHORIZED
from ..model_gateway.inbound.anthropic_stream import Observation
from ..model_gateway.inbound.codex_seat_upstream import (
    build_codex_seat_client,
    codex_seat_response_headers,
    codex_seat_upstream_problem,
)
from ..model_gateway.inbound.openai_view import anthropic_view, is_responses_body
from ..model_gateway.inbound.refusal_note import note_refusal
from ..model_gateway.inbound.refusals import InboundRefusal, openai_error_response, refusal
from ..model_gateway.inbound.seat_transcript import SeatCallRecord
from ..policy_evaluation.request_principal import load_seat_principal
from ..policy_evaluation.schema import ROUTE_SEAT
from .call_context import client_context
from .codex_seat_relay import buffered_codex_answer, send_codex_seat, streamed_codex_answer
from .content_reroute import route_unavailable
from .openai_service import BODY_INVALID_HINT, CODEX_CONTEXT_HEADERS
from .run_limits import run_limited_body
from .seat import REASON_SEAT_AUTHORIZATION_MISSING
from .seat_content import seat_content_plan
from .service import _read_body

CODEX_SEAT_PROVIDER = "openai_codex_seat"
CODEX_SEAT_DISPATCH_OWNER = "model_gateway_inbound_openai_codex_seat"
LOGIN_HINT = "Sign in with your own ChatGPT account in this Codex profile: run codex login."
EXPIRED_HINT = "The seat session ended. Start a new Codex seat session."
_ENGINE_HINT = "Codex is not allowed in this Workspace; a Workspace admin can allow it under the coding engines."


def codex_seat_refused(item: InboundRefusal | GatewayRefusal) -> Response:
    if isinstance(item, GatewayRefusal):
        hint = EXPIRED_HINT if item.reason == REASON_SEAT_SESSION_EXPIRED else ""
        item = refusal(item.state, item.reason, http_status=item.http_status, hint=hint)
    return openai_error_response(item)


async def _codex_seat_context(request: Request, db: AsyncSession) -> tuple[GatewayIdentity, Any, Any] | Response:
    identity = await resolve_seat_identity(db, request.headers)
    if isinstance(identity, GatewayRefusal):
        return codex_seat_refused(identity)
    session = await find_gateway_session(db, identity)
    if isinstance(session, GatewayRefusal):
        return codex_seat_refused(session)
    decision = await workspace_seat_decision(db, identity.workspace_id, codex=True, principal=await load_seat_principal(
        identity.user.id, session_id=session.id, client=str((session.metadata_ or {}).get("client") or "")))
    if not decision.allowed:
        return codex_seat_refused(refusal(STATE_DENIED, decision.reason, http_status=403))
    engine = await effective_engine(db, user_id=identity.user.id, workspace_id=identity.workspace_id)
    if ENGINE_CODEX not in engine.allowed:
        return codex_seat_refused(refusal(STATE_DENIED, REASON_ENGINE_NOT_ALLOWED, http_status=403, hint=_ENGINE_HINT))
    return identity, session, decision


@dataclass(frozen=True, slots=True)
class CodexSeatAdmission:
    identity: GatewayIdentity
    session_id: str
    body: dict[str, Any]
    view: dict[str, Any]
    payload: bytes


async def admit_codex_seat(request: Request, db: AsyncSession) -> CodexSeatAdmission | Response:
    context = await _codex_seat_context(request, db)
    if isinstance(context, Response):
        return context
    identity, session, decision = context
    outcome = gateway_outcome(request)
    outcome.bind(route=ROUTE_SEAT, workspace_id=identity.workspace_id, session_id=session.id,
                 user_id=identity.user.id)
    body = await _read_body(request, valid=is_responses_body, invalid_hint=BODY_INVALID_HINT)
    if isinstance(body, InboundRefusal):
        return codex_seat_refused(body)
    # The run's Codex model and budget, whatever the session asks; never a Claude model on this path.
    body = await run_limited_body(db, session.id, body, engine="codex")
    if isinstance(body, InboundRefusal):
        return codex_seat_refused(body)
    if decision.models and str(body.get("model") or "").strip() not in decision.models:
        # The Workspace's ``codex_seat_models``: another Codex model is refused, never swapped silently.
        return codex_seat_refused(refusal(STATE_DENIED, REASON_SEAT_MODEL_NOT_ALLOWED, http_status=403,
                                          hint="This Workspace allows these Codex models on your ChatGPT seat: "
                                               + ", ".join(decision.models) + "."))
    misconfigured = codex_seat_upstream_problem()
    if misconfigured:
        return codex_seat_refused(refusal(STATE_NEEDS_CONFIGURATION, misconfigured, http_status=503))
    if not str(request.headers.get("authorization") or "").strip():
        return codex_seat_refused(refusal(STATE_UNAUTHORIZED, REASON_SEAT_AUTHORIZATION_MISSING, http_status=401,
                                          hint=LOGIN_HINT))
    # The seat forwards the client's own body: the content decision reads that body, not the view.
    plan = await seat_content_plan(db, identity=identity, session=session, body=body, model=body["model"],
                                   headers=request.headers, outcome=outcome)
    if plan.refusal is not None:
        return codex_seat_refused(plan.refusal)
    if plan.reroute:  # the ChatGPT backend serves only the person's login: no governed alias to send it to
        return codex_seat_refused(route_unavailable(outcome, plan.reroute))
    sent = dict(plan.body or body)  # masked where the plan masks: exactly this body goes upstream
    view = anthropic_view(sent)
    await touch_presence(db, identity.session_key, model=sent["model"].strip())
    await db.commit()
    return CodexSeatAdmission(identity, session.id, sent, view, plan.payload)


@recorded(note=note_refusal)
async def handle_codex_seat_responses(request: Request, db: AsyncSession) -> Response:
    admitted = await admit_codex_seat(request, db)
    if isinstance(admitted, Response):
        return admitted
    identity, session_id, body, view = admitted.identity, admitted.session_id, admitted.body, admitted.view
    context = client_context(request.headers, CODEX_CONTEXT_HEADERS)
    client = build_codex_seat_client()
    started = time.perf_counter()
    outcome = gateway_outcome(request)
    upstream = await send_codex_seat(client, admitted.payload, request.headers, outcome)
    if isinstance(upstream, InboundRefusal):
        await client.aclose()
        return codex_seat_refused(upstream)
    await outcome.received(upstream.status_code)  # the headers arrived: sent, before any body is read
    notice = outcome.notice()
    headers = codex_seat_response_headers(upstream.headers)
    if notice:
        headers[HEADER_OBLIGATION] = notice
    # ChatGPT's rate-limit windows (``x-codex-primary/secondary-*``) into the presence allowance, like the Claude
    # seat: only the numbers, never a header value beyond them.
    await record_allowance(db, identity.session_key, parse_codex_allowance(upstream.headers), engine="codex")
    await db.commit()
    observation = Observation()

    def make_record() -> SeatCallRecord:
        return SeatCallRecord(
            session_id=session_id, user_id=identity.user.id, model=body["model"].strip(), body=view,
            observation=observation,
            upstream_request_id=headers.get("x-request-id", "") or headers.get("x-oai-request-id", ""),
            duration_ms=int((time.perf_counter() - started) * 1000), status_code=upstream.status_code,
            client_context=context, provider=CODEX_SEAT_PROVIDER, dispatch_owner=CODEX_SEAT_DISPATCH_OWNER,
        )

    if upstream.status_code >= 300 or body.get("stream") is not True:
        return await buffered_codex_answer(upstream, client, observation, headers, make_record)
    return streamed_codex_answer(upstream, client, observation, headers, make_record)


__all__ = [
    "CODEX_SEAT_DISPATCH_OWNER",
    "CODEX_SEAT_PROVIDER",
    "CodexSeatAdmission",
    "admit_codex_seat",
    "codex_seat_refused",
    "handle_codex_seat_responses",
]
