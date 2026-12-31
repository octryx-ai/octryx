"""Budgets, dispatch and relay of an admitted inbound call whose content was decided."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Mapping
from typing import Any

from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions.tool import BudgetLimitExceededError
from app.services.budget.enforcement import enforce_budget_limits

from ...runtime_limits import DEFAULT_APPROX_CHARS_PER_TOKEN
from ..agent_gateway.daily_budget import check_daily_budget
from ..agent_gateway.identity import GatewayIdentity
from ..budget.tool_definitions import RequestSizeUnknownError, messages_with_tool_definitions
from ..budget.unpriced_guard import UnpricedModelUnderCostCapError
from ..content_contract.gateway_stages import STAGE_BUDGET, STAGE_UPSTREAM
from ..content_routing.gateway_outcome import GatewayOutcome
from ..content_security.enforcement_inbound import HEADER_OBLIGATION
from ..gateway_contract.agent import STATE_DENIED, STATE_NEEDS_CONFIGURATION
from ..gateway_contract.errors import GATEWAY_STATE_RESPONSE_CONTRACT_VIOLATION
from ..gateway_contract.refusals import (
    REASON_BUDGET_EXCEEDED,
    REASON_BUDGET_REQUEST_SIZE_UNKNOWN,
    REASON_COUNT_TOKENS_UNSUPPORTED,
    InboundRefusal,
    refusal,
)
from ..model_gateway.inbound.admission import InboundAdmission
from ..model_gateway.inbound.anthropic_stream import Observation, SseRelay
from ..model_gateway.inbound.relay import relay_json, relay_stream
from ..model_gateway.inbound.transcript import GatewayCallRecord
from ..model_gateway.inbound.unanswered import dispatch_model_call
from ..model_gateway.inbound.upstream import (
    COUNT_TOKENS_PATH,
    MESSAGES_PATH,
    UpstreamAnswer,
    build_upstream_client,
    send_upstream,
)
from ..session.children.budget import REASON_CHILD_BUDGET_EXHAUSTED, child_budget_exhausted
from .call_context import client_context, render_refusal

logger = logging.getLogger(__name__)

MAX_COUNT_TOKENS_RESPONSE_BYTES = 64 * 1024
# Upstream statuses that mean "this LiteLLM does not offer token counting".
_COUNT_TOKENS_UNSUPPORTED_STATUSES = frozenset({404, 405, 501})
REASON_COUNT_TOKENS_INVALID = "count_tokens_response_invalid"


def governed_payload(body: Mapping[str, Any], admitted: InboundAdmission) -> dict[str, Any]:
    return {**body, "model": admitted.entry.model_group}


def upstream_refusal(outcome: GatewayOutcome, upstream: InboundRefusal) -> InboundRefusal:
    if isinstance(upstream, UpstreamAnswer):
        return outcome.named(upstream)
    return outcome.stopped(upstream, STAGE_UPSTREAM)


# Commits when it passes: the shadow session must be visible to the fresh session that records the call after the
# response. ``tools`` are the definitions as sent upstream: the transcript view of a Responses body keeps only names.
async def budget_refusal(
    db: AsyncSession, *, identity: GatewayIdentity, session_id: str, body: Mapping[str, Any],
    tools: Any, admitted: InboundAdmission,
) -> InboundRefusal | None:
    daily = await check_daily_budget(db, user_id=identity.user.id, workspace_id=identity.workspace_id)
    if not daily.allowed:
        return refusal(daily.state, daily.reason, http_status=403, hint=daily.hint())
    if daily.unresolved_attempts:
        logger.warning("gateway_daily_budget_unresolved_cost user=%s attempts=%s reported_cost=%s limit=%s",
                       identity.user.id, daily.unresolved_attempts, daily.spent_usd, daily.limit_usd)
    if (spent := await child_budget_exhausted(db, session_id)) is not None:
        return refusal(STATE_DENIED, REASON_CHILD_BUDGET_EXHAUSTED, http_status=403, hint=spent)
    messages = [{"role": "system", "content": body.get("system") or ""}, *body["messages"]]
    try:
        sized = await messages_with_tool_definitions(
            db, messages, tools, user_id=identity.user.id, project_id=identity.workspace_id)
        await enforce_budget_limits(
            db,
            session_id=session_id,
            user_id=identity.user.id,
            project_id=identity.workspace_id,
            runtimes=[{"provider_name": admitted.provider_name, "model": admitted.entry.alias}],
            messages=messages if sized is None else sized,
            max_completion_tokens=int(body.get("max_tokens") or 0),
            approx_chars_per_token=DEFAULT_APPROX_CHARS_PER_TOKEN,
        )
    except RequestSizeUnknownError:
        return refusal(STATE_DENIED, REASON_BUDGET_REQUEST_SIZE_UNKNOWN)
    except UnpricedModelUnderCostCapError as exc:
        return refusal(STATE_NEEDS_CONFIGURATION, exc.reason, hint=str(exc))
    except BudgetLimitExceededError:
        return refusal(STATE_DENIED, REASON_BUDGET_EXCEEDED)
    await db.commit()
    return None


# Also the path of a company model chosen in a seat session, so that call is governed exactly like one on this route; a
# reported kind's notice returns as x-octryx-obligation.
async def dispatch_governed(
    db: AsyncSession,
    *,
    headers: Mapping[str, str],
    identity: GatewayIdentity,
    session_id: str,
    body: dict[str, Any],
    payload: bytes,
    admitted: InboundAdmission,
    outcome: GatewayOutcome,
) -> Response:
    refused = await budget_refusal(db, identity=identity, session_id=session_id, body=body,
                                   tools=body.get("tools"), admitted=admitted)
    if refused is not None:
        return render_refusal(outcome.stopped(refused, STAGE_BUDGET))

    context = client_context(headers)

    def make_record(observation: Observation, request_id: str, duration_ms: int, refused: str) -> GatewayCallRecord:
        return GatewayCallRecord(
            session_id=session_id,
            user_id=identity.user.id,
            provider_name=admitted.provider_name,
            entry=admitted.entry,
            body=body,
            observation=observation,
            upstream_request_id=request_id,
            duration_ms=duration_ms,
            evidence=admitted.evidence,
            client_context=context,
            refused_reason=refused,
        )

    client = build_upstream_client(admitted.config)
    started = time.perf_counter()
    upstream = await dispatch_model_call(client, path=MESSAGES_PATH, body=payload, headers=headers,
                                         received=outcome.received, started=started, make_record=make_record)
    if isinstance(upstream, InboundRefusal):
        return with_notice(render_refusal(upstream_refusal(outcome, upstream)), outcome)
    observation = Observation()
    if body.get("stream") is True:
        relay = SseRelay(entry=admitted.entry, observation=observation)
        response = await relay_stream(upstream, client, relay, started=started, make_record=make_record)
    else:
        response = await relay_json(
            upstream, client, observation, entry=admitted.entry, started=started, make_record=make_record
        )
    return with_notice(response, outcome)


async def count_tokens_governed(
    db: AsyncSession, *, headers: Mapping[str, str], payload: bytes, admitted: InboundAdmission,
    outcome: GatewayOutcome,
) -> Response:
    await db.commit()
    client = build_upstream_client(admitted.config)
    try:
        upstream = await send_upstream(client, path=COUNT_TOKENS_PATH, body=payload, headers=headers,
                                       received=outcome.received)
        if isinstance(upstream, InboundRefusal):
            refused = upstream_refusal(outcome, upstream)
            if upstream.reason in {f"upstream_status_{code}" for code in _COUNT_TOKENS_UNSUPPORTED_STATUSES}:
                refused = outcome.named(refusal(STATE_NEEDS_CONFIGURATION, REASON_COUNT_TOKENS_UNSUPPORTED,
                                                http_status=404))
            return with_notice(render_refusal(refused), outcome)
        raw = b""
        async for chunk in upstream.aiter_bytes():
            raw += chunk
            if len(raw) > MAX_COUNT_TOKENS_RESPONSE_BYTES:
                raw = b""
                break
        await upstream.aclose()
    finally:
        await client.aclose()
    try:
        parsed = json.loads(raw) if raw else None
    except ValueError:
        parsed = None
    tokens = parsed.get("input_tokens") if isinstance(parsed, Mapping) else None
    if not isinstance(tokens, int) or isinstance(tokens, bool) or tokens < 0:
        return with_notice(render_refusal(
            InboundRefusal(GATEWAY_STATE_RESPONSE_CONTRACT_VIOLATION, REASON_COUNT_TOKENS_INVALID, 502)), outcome)
    return with_notice(JSONResponse({"input_tokens": tokens}), outcome)


def with_notice(response: Response, outcome: GatewayOutcome) -> Response:
    notice = outcome.notice()
    if notice:
        response.headers[HEADER_OBLIGATION] = notice
    return response


__all__ = [
    "budget_refusal",
    "count_tokens_governed",
    "dispatch_governed",
    "governed_payload",
    "upstream_refusal",
    "with_notice",
]
