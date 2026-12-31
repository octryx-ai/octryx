"""HTTP boundary from the inbound route to LiteLLM's Anthropic Messages surface."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace

import httpx

from ...gateway_contract.errors import (
    GATEWAY_STATE_CONFIGURATION_INVALID,
    GATEWAY_STATE_CONTEXT_PRESSURE,
    GATEWAY_STATE_TIMEOUT,
    GATEWAY_STATE_UNAUTHORIZED,
    GATEWAY_STATE_UNAVAILABLE,
    GATEWAY_STATE_UNREACHABLE,
    gateway_state_for_status,
)
from ...gateway_contract.refusals import InboundRefusal
from .. import upstream_retry
from ..health import state as health_state
from ..litellm.config import LiteLLMGatewayConfig
from ..upstream_retry import (
    DOWN_RETRY_AFTER_SECONDS,
    DOWN_RETRY_WINDOW_SECONDS,
    RETRY_TRANSPORT_ERRORS,
    RetryBudget,
    inbound_budget,
    retryable_status,
)
from .charge_state import ChargeState

MESSAGES_PATH = "/v1/messages"
COUNT_TOKENS_PATH = "/v1/messages/count_tokens"
RESPONSES_PATH = "/v1/responses"

# Claude Code aborts a stream that stays silent for 300 seconds; the upstream
# read timeout matches it so a long thinking pause is not cut short here first.
STREAM_READ_TIMEOUT_SECONDS = 300.0
# Bound on an upstream error body that is compared (never captured).
MAX_ERROR_BODY_BYTES = 64 * 1024

FORWARDED_REQUEST_HEADERS = ("anthropic-version", "anthropic-beta")
_RELAYED_RESPONSE_HEADERS = frozenset({"retry-after", "x-should-retry", "request-id"})
_RELAYED_RESPONSE_PREFIX = "anthropic-ratelimit-"
_CONTEXT_LENGTH_ERROR_CODE = "context_length_exceeded"

REASON_UPSTREAM_REDIRECTED = "upstream_redirected"
REASON_UPSTREAM_TIMEOUT = "upstream_timeout"
REASON_UPSTREAM_UNREACHABLE = "upstream_unreachable"
# LiteLLM did not answer and the health state says it is down (probe or calls in a row): not one lost connection.
REASON_MODEL_GATEWAY_DOWN = "model_gateway_down"
# No route to a seat provider (DNS, refused, connect timeout): the platform's egress allowlist, not a busy provider.
REASON_SEAT_UPSTREAM_UNREACHABLE = "seat_upstream_unreachable"


@dataclass(frozen=True, slots=True)
class UpstreamAnswer(InboundRefusal):
    pass


def upstream_transport() -> httpx.AsyncBaseTransport | None:
    return None


def build_upstream_client(config: LiteLLMGatewayConfig) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=config.endpoint.base_url,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {config.virtual_key}"},
        timeout=httpx.Timeout(
            connect=10.0,
            read=max(STREAM_READ_TIMEOUT_SECONDS, config.request_timeout_seconds),
            write=30.0,
            pool=10.0,
        ),
        transport=upstream_transport(),
        **config.transport.httpx_client_kwargs(),
        follow_redirects=False,
    )


def forwarded_request_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {name: headers[name] for name in FORWARDED_REQUEST_HEADERS if headers.get(name)}


def relayed_response_headers(headers: httpx.Headers) -> dict[str, str]:
    return {
        name: value
        for name, value in headers.items()
        if name in _RELAYED_RESPONSE_HEADERS or name.startswith(_RELAYED_RESPONSE_PREFIX)
    }


# ``received`` hears the status the moment the headers arrive, before any error body is read: the body crossed the
# transport, so the content record says sent. The client's Authorization and x-api-key never leave the platform.
# A call that served nothing is retried within a small budget (``upstream_retry``); while LiteLLM is down it is tried
# once and the engine is told when to come back. ``charge`` tells a caller whose call is cancelled what it may owe.
async def send_upstream(
    client: httpx.AsyncClient,
    *,
    path: str,
    body: bytes,
    headers: Mapping[str, str],
    received: Callable[[int], Awaitable[None]],
    charge: ChargeState | None = None,
) -> httpx.Response | InboundRefusal:
    charge = charge or ChargeState()
    origin = health_state.origin_of(str(client.base_url))
    budget = inbound_budget() if not health_state.is_down(origin) else RetryBudget(0, 0.0)
    seen_status = 0
    while True:
        request = client.build_request(
            "POST", upstream_path_for(client, path), content=body, headers=forwarded_request_headers(headers),
            extensions={"trace": charge.trace},
        )
        charge.begin()
        try:
            response = await client.send(request, stream=True)
        except httpx.TransportError as exc:
            charge.failed(exc)
            timed_out = isinstance(exc, httpx.TimeoutException)
            state = GATEWAY_STATE_TIMEOUT if timed_out else GATEWAY_STATE_UNREACHABLE
            reason = REASON_UPSTREAM_TIMEOUT if timed_out else REASON_UPSTREAM_UNREACHABLE
            health_state.record_transport_failure(origin, state, reason)
            if isinstance(exc, RETRY_TRANSPORT_ERRORS) and not health_state.is_down(origin) and await budget.wait():
                continue
            if seen_status:
                await received(seen_status)
            return replace(_not_reached(origin, state, reason), possible_charge=charge.possible)
        charge.answered(response)
        status = response.status_code
        seen_status = status
        if retryable_status(status):
            health_state.record_provider_error(origin, gateway_state_for_status(status), f"upstream_status_{status}",
                                               status)
            if await _retry_after_status(response, budget):
                continue
        elif 200 <= status < 300:
            health_state.record_success(origin)
        return await _answer(response, received, charge)


async def _retry_after_status(response: httpx.Response, budget: RetryBudget) -> bool:
    delay = budget.delay(response.headers.get("retry-after"))
    if delay is None:
        return False
    await response.aclose()
    await upstream_retry.sleep(delay)
    return True


async def _answer(
    response: httpx.Response, received: Callable[[int], Awaitable[None]], charge: ChargeState
) -> httpx.Response | UpstreamAnswer:
    relayed = False
    try:
        await received(response.status_code)
        if response.status_code < 300:
            relayed = True
            return response
        return replace(await _refusal_for_status(response), possible_charge=charge.possible)
    finally:
        if not relayed:
            await response.aclose()


def _not_reached(origin: str, state: str, reason: str) -> InboundRefusal:
    if health_state.is_down(origin):
        if health_state.down_for(origin) < DOWN_RETRY_WINDOW_SECONDS:
            # A young outage may be a restart: the engine retries at the probe's rhythm and the turn survives it.
            return InboundRefusal(
                GATEWAY_STATE_UNAVAILABLE, REASON_MODEL_GATEWAY_DOWN, 503,
                hint="The model gateway (LiteLLM) is down; the request can be retried.",
                headers={"retry-after": str(DOWN_RETRY_AFTER_SECONDS), "x-should-retry": "true"},
            )
        return InboundRefusal(
            GATEWAY_STATE_UNAVAILABLE, REASON_MODEL_GATEWAY_DOWN, 503,
            hint="The model gateway (LiteLLM) has been down for a while; send the turn again once it answers.",
            headers={"x-should-retry": "false"},
        )
    if state == GATEWAY_STATE_TIMEOUT:
        return InboundRefusal(GATEWAY_STATE_TIMEOUT, reason, 504)
    return InboundRefusal(GATEWAY_STATE_UNREACHABLE, reason, 502)


def upstream_path_for(client: httpx.AsyncClient, path: str) -> str:
    base_path = client.base_url.path.rstrip("/")
    return path[len("/v1") :] if base_path.endswith("/v1") else path


async def _compared_error_code(response: httpx.Response) -> str:
    raw = b""
    try:
        async for chunk in response.aiter_bytes():
            raw += chunk
            if len(raw) > MAX_ERROR_BODY_BYTES:
                return ""
    except httpx.HTTPError:
        return ""  # the status alone already decides the refusal
    try:
        body = json.loads(raw)
    except ValueError:
        return ""
    error = body.get("error") if isinstance(body, Mapping) else None
    code = error.get("code") if isinstance(error, Mapping) else None
    return code if isinstance(code, str) else ""


async def _refusal_for_status(response: httpx.Response) -> UpstreamAnswer:
    status = response.status_code
    relayed = relayed_response_headers(response.headers)
    reason = f"upstream_status_{status}"
    if 300 <= status < 400:
        return UpstreamAnswer(GATEWAY_STATE_CONFIGURATION_INVALID, REASON_UPSTREAM_REDIRECTED, 502)
    if status in (401, 403):
        # The platform's own virtual key was refused: a configuration problem the
        # client cannot fix by retrying or by signing in again.
        return UpstreamAnswer(
            GATEWAY_STATE_UNAUTHORIZED,
            reason,
            403,
            hint="The platform's model gateway credential was refused. Ask your Octryx administrator.",
        )
    if status == 400 and await _compared_error_code(response) == _CONTEXT_LENGTH_ERROR_CODE:
        return UpstreamAnswer(
            GATEWAY_STATE_CONTEXT_PRESSURE,
            reason,
            400,
            hint="The prompt is too long for the model's context window. Run /compact and retry.",
        )
    if status in (429, 529) or status >= 500:
        hint = "The model gateway is busy or unavailable; the request can be retried."
        return UpstreamAnswer(gateway_state_for_status(status), reason, status, hint=hint, headers=relayed)
    return UpstreamAnswer(
        gateway_state_for_status(status),
        reason,
        status if status in (400, 404, 413, 422) else 400,
        hint="The model gateway rejected the request.",
        headers=relayed,
    )


__all__ = [
    "COUNT_TOKENS_PATH",
    "FORWARDED_REQUEST_HEADERS",
    "MESSAGES_PATH",
    "REASON_MODEL_GATEWAY_DOWN",
    "RESPONSES_PATH",
    "STREAM_READ_TIMEOUT_SECONDS",
    "UpstreamAnswer",
    "build_upstream_client",
    "forwarded_request_headers",
    "relayed_response_headers",
    "send_upstream",
    "upstream_transport",
]


def no_seat_route() -> InboundRefusal:
    from ...gateway_contract.agent import STATE_NEEDS_CONFIGURATION

    return InboundRefusal(STATE_NEEDS_CONFIGURATION, REASON_SEAT_UPSTREAM_UNREACHABLE, 503)
