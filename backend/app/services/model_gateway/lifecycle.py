"""What the model gateway runs in every API process: the health probe of the bundled LiteLLM and, at shutdown, the
pooled seat upstream clients (one per upstream and loop)."""

from __future__ import annotations

from .health import GatewayHealthProbe

_probe = GatewayHealthProbe()


async def start_model_gateway() -> None:
    await _probe.start()


async def stop_model_gateway() -> None:
    from .inbound.seat_upstream import close_seat_clients

    await _probe.stop()
    await close_seat_clients()


__all__ = ["start_model_gateway", "stop_model_gateway"]
