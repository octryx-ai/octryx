"""Asks the bundled LiteLLM every few seconds whether it lives, so an outage shows before a turn runs into it."""

from __future__ import annotations

import asyncio
import contextlib
import logging

import httpx

from ...gateway_contract.errors import GATEWAY_STATE_TIMEOUT, GATEWAY_STATE_UNAVAILABLE, GATEWAY_STATE_UNREACHABLE
from . import state

logger = logging.getLogger(__name__)

PROBE_SECONDS = 15.0
PROBE_TIMEOUT_SECONDS = 3.0
# LiteLLM's own process check: no model call, no provider, no cost.
LIVELINESS_PATH = "/health/liveliness"

REASON_PROBE_TIMEOUT = "probe_timeout"


def bundled_origin() -> str:
    from ...gateway_contract.bundled import bundled_url

    url = bundled_url()
    return state.origin_of(url) if url else ""


async def probe_once(client: httpx.AsyncClient) -> bool | None:
    from ...gateway_contract.bundled import bundled_url

    url = bundled_url()
    if not url:
        return None
    origin = state.origin_of(url)
    try:
        response = await client.get(f"{url}{LIVELINESS_PATH}")
    except httpx.TimeoutException:
        state.record_probe(origin, ok=False, state=GATEWAY_STATE_TIMEOUT, reason=REASON_PROBE_TIMEOUT)
        return False
    except httpx.TransportError:
        state.record_probe(origin, ok=False, state=GATEWAY_STATE_UNREACHABLE, reason=state.REASON_PROBE_UNREACHABLE)
        return False
    ok = response.status_code < 300
    state.record_probe(origin, ok=ok, state=GATEWAY_STATE_UNAVAILABLE, reason=f"probe_status_{response.status_code}")
    return ok


class GatewayHealthProbe:
    def __init__(self, *, interval_seconds: float = PROBE_SECONDS) -> None:
        self.interval_seconds = interval_seconds
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if self._task is None and bundled_origin():
            self._task = asyncio.create_task(self._loop(), name="model-gateway-health-probe")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
            self._task = None

    async def _loop(self) -> None:
        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT_SECONDS, trust_env=False) as client:
            while True:
                try:
                    await probe_once(client)
                except Exception:  # noqa: BLE001 - the next round probes again
                    logger.warning("Model gateway health probe round failed", exc_info=True)
                await asyncio.sleep(self.interval_seconds)


__all__ = ["LIVELINESS_PATH", "PROBE_SECONDS", "GatewayHealthProbe", "bundled_origin", "probe_once"]
