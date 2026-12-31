"""The bounded retry of a LiteLLM call that served nothing (a connection that never opened, 429/502/503/529 before any
answer byte); one LiteLLM may have served (a read timeout, a 500, a 504, after the first byte) is never sent twice."""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime

import httpx

from ...time_utils import utc_now_aware
from ..model_dispatch.turn import current_turn

RETRY_STATUSES = frozenset({429, 502, 503, 529})
# Not served: the connection never opened, so the request never reached LiteLLM.
RETRY_TRANSPORT_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout)
# Every failure raised before the request leaves. Those beyond the retried ones (no free connection, a proxy that
# refused the tunnel, a bad scheme) are not sent again here, but they cost nothing, so another target may be tried.
UNSENT_TRANSPORT_ERRORS = (*RETRY_TRANSPORT_ERRORS, httpx.PoolTimeout, httpx.ProxyError, httpx.UnsupportedProtocol)

INBOUND_RETRIES, INBOUND_SECONDS = 2, 8.0
# The runtime chain retries a transient error once more on the same runtime (``retry_policy``): 2 × 3 calls at most.
PLATFORM_RETRIES, PLATFORM_SECONDS = 2, 20.0
BACKOFF_BASE_SECONDS = 0.5
BACKOFF_FACTOR = 4.0
JITTER = 0.2
# What the gateway tells an engine while LiteLLM is down: try again after the next probe, while the outage is young
# (a LiteLLM restart takes about 15 s). Past the window it says stop: an engine that honours Retry-After would
# otherwise keep a turn running for minutes instead of ending it as model_gateway_unavailable.
DOWN_RETRY_AFTER_SECONDS = 15
DOWN_RETRY_WINDOW_SECONDS = 60


async def sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)


def parse_retry_after(value: str | None) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    if text.isascii() and text.isdigit():
        return float(text)
    try:
        moment = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        return None
    return max(0.0, (moment - utc_now_aware()).total_seconds())


def backoff_seconds(retry_index: int) -> float:
    base = BACKOFF_BASE_SECONDS * BACKOFF_FACTOR**retry_index
    return base * random.uniform(1 - JITTER, 1 + JITTER)  # noqa: S311 - jitter, not a secret


@dataclass(slots=True)
class RetryBudget:
    retries: int
    seconds: float
    used: int = 0
    started: float = field(default_factory=time.monotonic)
    # False for a read such as the model catalog: it needs time in the turn, not a model attempt.
    needs_attempt: bool = True

    # The wait before the next attempt, or None when the budget is spent; a Retry-After beyond it ends the retries
    # and the caller relays it instead. The coding engines retry on their own as well, so the budget is small.
    def delay(self, retry_after: str | None = None) -> float | None:
        if self.used >= self.retries:
            return None
        asked = parse_retry_after(retry_after)
        wait = asked if asked is not None else backoff_seconds(self.used)
        if turn := current_turn():
            allowed = turn.permits(wait) if self.needs_attempt else turn.open_after(wait)
            if not allowed:
                return None
        if wait > self.seconds - (time.monotonic() - self.started):
            return None
        self.used += 1
        return wait

    async def wait(self, retry_after: str | None = None) -> bool:
        delay = self.delay(retry_after)
        if delay is None:
            return False
        await sleep(delay)
        return True


def inbound_budget() -> RetryBudget:
    return RetryBudget(INBOUND_RETRIES, INBOUND_SECONDS)


def platform_budget() -> RetryBudget:
    return RetryBudget(PLATFORM_RETRIES, PLATFORM_SECONDS)


def retryable_status(status: int) -> bool:
    return status in RETRY_STATUSES


def possibly_charged_status(status: int) -> bool:
    return 200 <= status < 300 or status == 408 or status >= 500 and not retryable_status(status)


__all__ = [
    "DOWN_RETRY_AFTER_SECONDS",
    "DOWN_RETRY_WINDOW_SECONDS",
    "RETRY_STATUSES",
    "RETRY_TRANSPORT_ERRORS",
    "UNSENT_TRANSPORT_ERRORS",
    "RetryBudget",
    "backoff_seconds",
    "inbound_budget",
    "parse_retry_after",
    "platform_budget",
    "possibly_charged_status",
    "retryable_status",
    "sleep",
]
