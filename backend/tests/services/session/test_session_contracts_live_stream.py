"""The live session stream: delivery, dropped sockets and the long-run completion notification."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.services.session_contracts.live_stream import SessionStreamManager
from app.time_utils import utc_now_aware


class _Socket:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.closed = False

    async def accept(self) -> None:
        return None

    async def send_json(self, payload: dict) -> None:
        if self.closed:
            raise RuntimeError("socket closed")
        self.sent.append(payload)


def _types(socket: _Socket) -> list[str]:
    return [message["type"] for message in socket.sent]


@pytest.mark.asyncio
async def test_an_event_reaches_only_the_subscribers_of_its_session():
    manager = SessionStreamManager()
    first, second, other = _Socket(), _Socket(), _Socket()
    await manager.connect("s1", first)
    await manager.connect("s1", second)
    await manager.connect("s2", other)

    await manager.publish("s1", "message", {"type": "spoofed", "sessionId": "s2", "text": "hi"}, exclude={second})

    # The envelope wins over the payload.
    assert first.sent[-1] == {"type": "message", "sessionId": "s1", "text": "hi"}
    assert _types(second) == ["connected"]
    assert _types(other) == ["connected"]


@pytest.mark.asyncio
async def test_a_closed_socket_is_dropped_and_the_others_still_receive():
    manager = SessionStreamManager()
    dead, alive = _Socket(), _Socket()
    await manager.connect("s1", dead)
    await manager.connect("s1", alive)
    dead.closed = True

    await manager.publish("s1", "message")
    dead.closed = False
    await manager.publish("s1", "message")

    assert _types(alive).count("message") == 2
    assert "message" not in _types(dead)


@pytest.mark.asyncio
async def test_a_long_run_notifies_once_and_keeps_the_scope_it_started_with():
    manager = SessionStreamManager()
    socket = _Socket()
    await manager.connect("child", socket)
    await manager.mark_run_started("child", started_at=utc_now_aware() - timedelta(seconds=31),
                                   notification_scope=" Tree ", root_session_id="root", coordinator_mode="Auto")

    ended = {"runStatus": "failed", "runCompletionReason": "error"}
    await manager.publish("child", "run_state", ended)
    await manager.publish("child", "run_state", ended)

    assert _types(socket) == ["connected", "run_state", "completion_notification", "run_state"]
    notification = socket.sent[2]
    assert (notification["notificationScope"], notification["rootSessionId"], notification["coordinatorMode"]) == (
        "tree", "root", "auto")
    assert (notification["runStatus"], notification["runCompletionReason"]) == ("failed", "error")


@pytest.mark.asyncio
async def test_a_run_waiting_for_approval_is_still_tracked():
    manager = SessionStreamManager()
    socket = _Socket()
    await manager.connect("s1", socket)
    await manager.mark_run_started("s1", started_at=utc_now_aware() - timedelta(minutes=2))

    await manager.publish("s1", "run_state", {"runStatus": "awaiting_approval"})
    await manager.publish("s1", "run_state", {"runStatus": "completed"})

    assert _types(socket)[-1] == "completion_notification"
