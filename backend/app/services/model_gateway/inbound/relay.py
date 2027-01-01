"""Turn an admitted upstream response into the client response, then record it."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable
from typing import Any, Protocol

import anyio
import httpx
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.types import Receive, Scope, Send

from ...gateway_contract.errors import (
    GATEWAY_STATE_RESPONSE_CONTRACT_VIOLATION,
    GATEWAY_STATE_TIMEOUT,
    GATEWAY_STATE_UNREACHABLE,
)
from .anthropic_stream import (
    PING_EVENT,
    REASON_MISSING_MESSAGE_START,
    REASON_RESPONSE_NOT_JSON,
    Observation,
    RelayRefused,
    SseRelay,
    relay_json_message,
)
from .refusals import ERROR_TYPE_OVERLOADED, ERROR_TYPE_RATE_LIMIT, InboundRefusal, anthropic_error_response
from .transcript import GatewayCallRecord, record_gateway_call
from .upstream import relayed_response_headers

# Claude Code aborts a stream after 300 silent seconds, and a Bedrock upstream sends no pings of its own.
KEEPALIVE_PING_SECONDS = 20.0
MAX_RESPONSE_BODY_BYTES = 16 * 1024 * 1024
REASON_UPSTREAM_READ_TIMEOUT = "upstream_read_timeout"
REASON_UPSTREAM_READ_FAILED = "upstream_read_failed"
REASON_RESPONSE_TOO_LARGE = "response_body_too_large"
# The client left (or the relay broke) before an answer was handed over.
REASON_RELAY_ABORTED = "relay_aborted"
_MAYBE_BILLED_REASONS = frozenset({REASON_UPSTREAM_READ_TIMEOUT, REASON_UPSTREAM_READ_FAILED, REASON_RELAY_ABORTED})

RecordFactory = Callable[[Observation, str, int, str], GatewayCallRecord]
ErrorRenderer = Callable[[InboundRefusal], Response]
JsonAnswer = Callable[[Any, Any, Observation], dict[str, Any]]


class StreamRelay(Protocol):
    observation: Observation

    @property
    def verified(self) -> bool: ...

    def feed(self, chunk: bytes) -> list[bytes]: ...

    def finish(self) -> list[bytes]: ...

    def interrupted(self) -> list[bytes]: ...


_STATUS_FOR_UPSTREAM_ERROR_TYPE = {ERROR_TYPE_RATE_LIMIT: 429, ERROR_TYPE_OVERLOADED: 529}


def refusal_for_relay(exc: RelayRefused, headers: dict[str, str]) -> InboundRefusal:
    if exc.upstream_error_type:
        status = _STATUS_FOR_UPSTREAM_ERROR_TYPE.get(exc.upstream_error_type, 502)
        return InboundRefusal(
            exc.state, exc.reason, status, hint="The model stream failed; the request can be retried.", headers=headers
        )
    # A contract or served-model violation is deterministic for this
    # configuration: tell the client not to retry it.
    return InboundRefusal(
        exc.state,
        exc.reason,
        502,
        hint="The model gateway answered outside its admitted contract; the answer was discarded.",
        headers={**headers, "x-should-retry": "false"},
    )


def _read_failure(exc: httpx.HTTPError, headers: dict[str, str]) -> InboundRefusal:
    headers = {**headers, "x-should-retry": "false"}
    if isinstance(exc, httpx.TimeoutException):
        return InboundRefusal(GATEWAY_STATE_TIMEOUT, REASON_UPSTREAM_READ_TIMEOUT, 504, headers=headers)
    return InboundRefusal(GATEWAY_STATE_UNREACHABLE, REASON_UPSTREAM_READ_FAILED, 502, headers=headers)


def _refusal(exc: RelayRefused | httpx.HTTPError, headers: dict[str, str]) -> InboundRefusal:
    return refusal_for_relay(exc, headers) if isinstance(exc, RelayRefused) else _read_failure(exc, headers)


# One upstream call: closed and recorded exactly once, also when the client leaves while it is read or answered.
class _UpstreamCall:
    def __init__(self, response: httpx.Response, client: httpx.AsyncClient, observation: Observation, *,
                 started: float, make_record: RecordFactory) -> None:
        self._response = response
        self._client = client
        self._observation = observation
        self._started = started
        self._make_record = make_record
        self._settled = False
        self.headers = relayed_response_headers(response.headers)
        self.pending: asyncio.Future[Any] | None = None

    async def settle(self, refused_reason: str = "") -> None:
        if self._settled:
            return
        self._settled = True
        with anyio.CancelScope(shield=True):
            try:
                await self._close()
            finally:
                # A refusal without usage is recorded only when the upstream may have billed the call it started.
                if not refused_reason or refused_reason in _MAYBE_BILLED_REASONS or self._observation.usage:
                    duration_ms = int((time.perf_counter() - self._started) * 1000)
                    await record_gateway_call(self._make_record(
                        self._observation, self.headers.get("request-id", ""), duration_ms, refused_reason))

    async def _close(self) -> None:
        if self.pending is not None:
            # The read must be over before its connection is closed under it.
            self.pending.cancel()
            await asyncio.gather(self.pending, return_exceptions=True)
        try:
            await self._response.aclose()
        finally:
            await self._client.aclose()


# A body iterator the server never started, or left suspended in a send, does not run its own cleanup.
class _RelayedResponse(StreamingResponse):
    def __init__(self, call: _UpstreamCall, body: AsyncIterator[bytes], **kwargs: Any) -> None:
        super().__init__(body, **kwargs)
        self._call = call

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self._call.settle()


async def _verified_head(
    relay: SseRelay | StreamRelay, iterator: AsyncIterator[bytes], missing_start_reason: str
) -> list[bytes]:
    head: list[bytes] = []
    while not relay.verified:
        try:
            chunk = await iterator.__anext__()
        except StopAsyncIteration:
            head.extend(relay.finish())
            if not relay.verified:
                raise RelayRefused(GATEWAY_STATE_RESPONSE_CONTRACT_VIOLATION, missing_start_reason) from None
            break
        head.extend(relay.feed(chunk))
    return head


async def _relayed_body(
    call: _UpstreamCall, relay: SseRelay | StreamRelay, iterator: AsyncIterator[bytes], head: list[bytes],
    keepalive: bytes,
) -> AsyncIterator[bytes]:
    observation = relay.observation
    try:
        try:
            for piece in head:
                yield piece
            while True:
                if call.pending is None:
                    call.pending = asyncio.ensure_future(iterator.__anext__())
                done, _ = await asyncio.wait({call.pending}, timeout=KEEPALIVE_PING_SECONDS)
                if not done:
                    yield keepalive
                    continue
                task, call.pending = call.pending, None
                try:
                    chunk = task.result()
                except StopAsyncIteration:
                    break
                for piece in relay.feed(chunk):
                    yield piece
            for piece in relay.finish():
                yield piece
            if observation.stop_reason and not observation.upstream_error_type:
                # A body ending after a ``message_delta`` with a stop reason is a
                # complete answer even without ``message_stop``.
                observation.stream_completed = True
        except (RelayRefused, httpx.HTTPError):
            pass  # an incomplete answer, handled like an upstream that just stops
        if not observation.stream_completed and not observation.upstream_error_type:
            # The status is already sent and the call is never repeated here: the client is told in the stream.
            for piece in relay.interrupted():
                yield piece
    finally:
        await call.settle()


async def relay_stream(
    response: httpx.Response,
    client: httpx.AsyncClient,
    relay: SseRelay | StreamRelay,
    *,
    started: float,
    make_record: RecordFactory,
    render: ErrorRenderer = anthropic_error_response,
    keepalive: bytes = PING_EVENT,
    missing_start_reason: str = REASON_MISSING_MESSAGE_START,
) -> Response:
    call = _UpstreamCall(response, client, relay.observation, started=started, make_record=make_record)
    iterator = response.aiter_bytes()
    try:
        head = await _verified_head(relay, iterator, missing_start_reason)
    except (RelayRefused, httpx.HTTPError) as exc:
        refused = _refusal(exc, call.headers)
        await call.settle(refused.reason)
        return render(refused)
    except BaseException:  # the client left, or a defect: the call is closed and recorded, then the error goes on
        await call.settle(REASON_RELAY_ABORTED)
        raise
    return _RelayedResponse(
        call,
        _relayed_body(call, relay, iterator, head, keepalive),
        status_code=response.status_code,
        media_type="text/event-stream",
        headers={**call.headers, "cache-control": "no-cache"},
    )


async def _json_body(response: httpx.Response) -> Any:
    raw = b""
    async for chunk in response.aiter_bytes():
        raw += chunk
        if len(raw) > MAX_RESPONSE_BODY_BYTES:
            raise RelayRefused(GATEWAY_STATE_RESPONSE_CONTRACT_VIOLATION, REASON_RESPONSE_TOO_LARGE)
    try:
        return json.loads(raw)
    except ValueError:
        raise RelayRefused(GATEWAY_STATE_RESPONSE_CONTRACT_VIOLATION, REASON_RESPONSE_NOT_JSON) from None


async def relay_json(
    response: httpx.Response,
    client: httpx.AsyncClient,
    observation: Observation,
    *,
    entry: Any,
    started: float,
    make_record: RecordFactory,
    render: ErrorRenderer = anthropic_error_response,
    answer: JsonAnswer = relay_json_message,
) -> Response:
    call = _UpstreamCall(response, client, observation, started=started, make_record=make_record)
    try:
        content = answer(entry, await _json_body(response), observation)
    except (RelayRefused, httpx.HTTPError) as exc:
        refused = _refusal(exc, call.headers)
        await call.settle(refused.reason)
        return render(refused)
    except BaseException:  # as in ``relay_stream``
        await call.settle(REASON_RELAY_ABORTED)
        raise
    await call.settle()
    return JSONResponse(status_code=response.status_code, content=content, headers=call.headers)


__all__ = [
    "KEEPALIVE_PING_SECONDS",
    "MAX_RESPONSE_BODY_BYTES",
    "StreamRelay",
    "refusal_for_relay",
    "relay_json",
    "relay_stream",
]
