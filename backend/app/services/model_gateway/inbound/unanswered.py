"""Dispatch of an inbound model call, and its settlement when it ends before an answer began."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace

import anyio
import httpx

from ....finish_write import finish_write
from .anthropic_stream import Observation
from .charge_state import ChargeState
from .refusals import InboundRefusal
from .relay import REASON_RELAY_ABORTED, RecordFactory
from .transcript import record_gateway_call
from .upstream import send_upstream

logger = logging.getLogger(__name__)

_HINT = "The model call may have been charged although no answer arrived; it is not repeated automatically."
_RETRY_HEADERS = frozenset({"retry-after", "x-should-retry"})


# Only for model calls: token counting is free, so its failures keep the upstream's retry advice. An answer is returned
# with its client open, for the relay to settle.
async def dispatch_model_call(
    client: httpx.AsyncClient, *, path: str, body: bytes, headers: Mapping[str, str],
    received: Callable[[int], Awaitable[None]], started: float, make_record: RecordFactory,
) -> httpx.Response | InboundRefusal:
    charge = ChargeState()
    try:
        upstream = await send_upstream(client, path=path, body=body, headers=headers, received=received, charge=charge)
    except BaseException:  # the caller left, or a defect: the call is closed and recorded, then the error goes on
        await _settle(client, REASON_RELAY_ABORTED, charge.request_id, charged=charge.possible, started=started,
                      make_record=make_record)
        raise
    if not isinstance(upstream, InboundRefusal):
        return upstream
    await _settle(client, upstream.reason, upstream.headers.get("request-id", ""), charged=upstream.possible_charge,
                  started=started, make_record=make_record)
    if not upstream.possible_charge:
        return upstream
    kept = {name: value for name, value in upstream.headers.items() if name not in _RETRY_HEADERS}
    return replace(upstream, hint=_HINT, headers={**kept, "x-should-retry": "false"})


async def _settle(client: httpx.AsyncClient, reason: str, request_id: str, *, charged: bool, started: float,
                  make_record: RecordFactory) -> None:
    async def settle() -> None:
        try:
            await client.aclose()
        except Exception as exc:  # noqa: BLE001 - a failed close must not replace the call's own outcome
            logger.warning("Model gateway client close failed (error_class=%s)", type(exc).__name__)
        if charged:
            duration_ms = int((time.perf_counter() - started) * 1000)
            await record_gateway_call(make_record(Observation(), request_id, duration_ms, reason))

    # The scope holds back a cancelled anyio scope, ``finish_write`` a cancelled task.
    with anyio.CancelScope(shield=True):
        await finish_write(settle())


__all__ = ["dispatch_model_call"]
