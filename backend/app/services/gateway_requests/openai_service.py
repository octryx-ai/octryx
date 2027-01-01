"""The inbound OpenAI Responses gateway for Codex (POST /api/v1/model-gateway/openai/v1/responses)."""

from __future__ import annotations

import functools
import time
from collections.abc import Mapping
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..agent_gateway.engine_keys import ENGINE_CODEX
from ..agent_gateway.identity import GatewayIdentity
from ..content_contract.gateway_stages import STAGE_BUDGET
from ..content_routing.gateway_outcome import GatewayOutcome, gateway_outcome, recorded
from ..gateway_contract.agent import STATE_DENIED
from ..model_gateway.inbound.admission import InboundAdmission
from ..model_gateway.inbound.anthropic_stream import Observation
from ..model_gateway.inbound.openai_view import anthropic_view, is_responses_body
from ..model_gateway.inbound.refusal_note import note_refusal
from ..model_gateway.inbound.refusals import REASON_ADDITIONAL_TOOLS, InboundRefusal, openai_error_response, refusal
from ..model_gateway.inbound.relay import relay_json, relay_stream
from ..model_gateway.inbound.responses_namespaces import NamespaceMap, flatten_request, offers_additional_tools
from ..model_gateway.inbound.responses_stream import (
    KEEPALIVE_COMMENT,
    REASON_MISSING_RESPONSE_CREATED,
    ResponsesSseRelay,
    relay_json_response,
)
from ..model_gateway.inbound.transcript import GatewayCallRecord
from ..model_gateway.inbound.unanswered import dispatch_model_call
from ..model_gateway.inbound.upstream import RESPONSES_PATH, build_upstream_client
from .call_context import client_context
from .governed_dispatch import budget_refusal, upstream_refusal, with_notice
from .model_routes import engine_refusal, governed_models
from .service import admitted_request, governed_plan, log_context_size

# Codex's own correlation headers on a Responses call (codex-rs ``codex-api``: ``build_session_headers`` sets
# ``session-id`` / ``thread-id``, ``ResponsesClient`` sets ``x-openai-subagent`` for review/compact sub-agents).
CODEX_CONTEXT_HEADERS = {
    "session-id": "codex_session_id",
    "thread-id": "codex_thread_id",
    "x-openai-subagent": "codex_subagent",
}
BODY_INVALID_HINT = "The request body is not a valid OpenAI Responses request."
OWNED_BY = "octryx"
_ENGINE_HINT = "Codex is not allowed in this Workspace; a Workspace admin can allow it under the coding engines."


@recorded(note=note_refusal)
async def handle_responses(request: Request, db: AsyncSession) -> Response:
    resolved = await admitted_request(request, db, render=openai_error_response, valid=is_responses_body,
                                      invalid_hint=BODY_INVALID_HINT, engine=ENGINE_CODEX)
    if isinstance(resolved, Response):
        return resolved
    identity, session_id, body, admitted = resolved
    # Only Codex speaks this route: a Workspace that does not allow Codex (``agent_gateway.engines``) refuses it.
    engine_refused = await engine_refusal(db, identity, ENGINE_CODEX, hint=_ENGINE_HINT)
    if engine_refused is not None:
        return openai_error_response(engine_refused)
    if offers_additional_tools(body):
        return openai_error_response(refusal(STATE_DENIED, REASON_ADDITIONAL_TOOLS, http_status=400))
    # Codex's namespace tools as plain function tools (``responses_namespaces``): the content decision reads the
    # body that is forwarded, flat names included.
    flattened, names = flatten_request(body)
    view = anthropic_view(body)
    log_context_size(view, session_id=session_id)
    plan, admitted = await governed_plan(db, request=request, identity=identity, session_id=session_id,
                                         admitted=admitted, build=lambda target: responses_payload(flattened, target))
    if plan.refusal is not None:
        return openai_error_response(plan.refusal)
    outcome = gateway_outcome(request)
    budget = await budget_refusal(db, identity=identity, session_id=session_id,
                                  body={**view, "max_tokens": _output_limit(flattened, admitted)},
                                  tools=flattened.get("tools"), admitted=admitted)
    if budget is not None:
        return openai_error_response(outcome.stopped(budget, STAGE_BUDGET))
    return await _dispatch(request.headers, identity=identity, session_id=session_id, payload=plan.payload,
                           stream=flattened.get("stream") is True, names=names, view=view, admitted=admitted,
                           outcome=outcome)


LOCAL_MIN_OUTPUT_TOKENS = 8192
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "host.docker.internal"})


def local_upstream(base_url: object) -> bool:
    from urllib.parse import urlsplit

    host = (urlsplit(str(base_url or "")).hostname or "").lower()
    return host in _LOCAL_HOSTS or host.endswith(".local")


# The alias' answer budget when the client sends none (Codex never does), at least the floor a local reasoning model
# needs (it stops mid-thought below about 8k).
def responses_payload(flattened: Mapping[str, Any], admitted: InboundAdmission) -> dict[str, Any]:
    payload = dict(flattened)
    if payload.get("max_output_tokens") is None and admitted.entry.max_output_tokens:  # absent or an explicit null
        payload["max_output_tokens"] = admitted.entry.max_output_tokens
    if local_upstream(admitted.config.endpoint.base_url):
        given = payload.get("max_output_tokens")
        if not isinstance(given, int) or given < LOCAL_MIN_OUTPUT_TOKENS:
            payload["max_output_tokens"] = LOCAL_MIN_OUTPUT_TOKENS
    return {**payload, "model": admitted.entry.model_group}


# The budget counts what the upstream is allowed to generate, so it reads the limit off the payload of the alias the
# call finally runs on (a content reroute changes it). 0: no usable limit is sent.
def _output_limit(flattened: Mapping[str, Any], admitted: InboundAdmission) -> int:
    limit = responses_payload(flattened, admitted).get("max_output_tokens")
    return limit if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0 else 0


async def _dispatch(
    headers: Mapping[str, str], *, identity: GatewayIdentity, session_id: str, payload: bytes, stream: bool,
    names: NamespaceMap, view: Mapping[str, Any], admitted: InboundAdmission, outcome: GatewayOutcome,
) -> Response:
    context = client_context(headers, CODEX_CONTEXT_HEADERS)

    def make_record(observation: Observation, request_id: str, duration_ms: int, refused: str) -> GatewayCallRecord:
        return GatewayCallRecord(
            session_id=session_id, user_id=identity.user.id, provider_name=admitted.provider_name,
            entry=admitted.entry, body=view, observation=observation, upstream_request_id=request_id,
            duration_ms=duration_ms, evidence=admitted.evidence, client_context=context, refused_reason=refused,
        )

    client = build_upstream_client(admitted.config)
    started = time.perf_counter()
    # ``headers={}``: nothing of the client request travels upstream (its Authorization is the platform token).
    upstream = await dispatch_model_call(client, path=RESPONSES_PATH, body=payload, headers={},
                                         received=outcome.received, started=started, make_record=make_record)
    if isinstance(upstream, InboundRefusal):
        return with_notice(openai_error_response(upstream_refusal(outcome, upstream)), outcome)
    observation = Observation()
    if stream:
        relay = ResponsesSseRelay(entry=admitted.entry, observation=observation, names=names)
        response = await relay_stream(upstream, client, relay, started=started, make_record=make_record,
                                      render=openai_error_response, keepalive=KEEPALIVE_COMMENT,
                                      missing_start_reason=REASON_MISSING_RESPONSE_CREATED)
    else:
        response = await relay_json(upstream, client, observation, entry=admitted.entry, started=started,
                                    make_record=make_record, render=openai_error_response,
                                    answer=functools.partial(relay_json_response, names=names))
    return with_notice(response, outcome)


async def handle_openai_list_models(request: Request, db: AsyncSession) -> Response:
    models = await governed_models(request, db, render=openai_error_response, engine=ENGINE_CODEX,
                                   engine_hint=_ENGINE_HINT)
    if isinstance(models, Response):
        return models
    return JSONResponse({"object": "list", "data": [
        {"id": model.id, "object": "model", "owned_by": OWNED_BY, "display_name": model.display_name,
         "description": model.description} for model in models]})


__all__ = [
    "CODEX_CONTEXT_HEADERS",
    "handle_openai_list_models",
    "handle_responses",
    "responses_payload",
]
