"""A tick's turn messages to the device, held until the tick's transaction is committed (``devices.channel``)."""

from __future__ import annotations

import logging
from typing import Any

from .channel_protocol import REASON_CHANNEL_ERROR, DeviceChannelConnection

logger = logging.getLogger(__name__)

# Each is stored as ``sent`` by the tick and set back to pending when the device reconnects (``welcome_streams``), so
# one lost after the commit is delivered again. Other messages have no such recovery and go out at once.
HELD_UNTIL_COMMIT = frozenset({"job_offer", "cancel", "approval_decision"})


class TurnOutbox:
    # Stands in for one connection during its ticks; keep one per connection, handlers compare its identity.

    def __init__(self, connection: DeviceChannelConnection) -> None:
        self.connection = connection
        self._held: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self.connection, name)

    async def send(self, message_type: str, body: dict[str, Any], **extra: Any) -> None:
        if message_type in HELD_UNTIL_COMMIT:
            self._held.append((message_type, body, extra))
        else:
            await self.connection.send(message_type, body, **extra)

    @property
    def holding(self) -> bool:
        return bool(self._held)

    def discard(self) -> None:
        self._held.clear()

    async def deliver(self) -> bool:
        held, self._held = self._held, []
        try:
            for message_type, body, extra in held:
                await self.connection.send(message_type, body, **extra)
        except Exception:  # noqa: BLE001 - already stored as sent: only a reconnect delivers it again
            logger.warning("device_channel.turn_delivery_failed device=%s", self.connection.device_id, exc_info=True)
            await self.connection.close(REASON_CHANNEL_ERROR)
            return False
        return True


__all__ = ["HELD_UNTIL_COMMIT", "TurnOutbox"]
