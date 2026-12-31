"""Closing a chat during the first companion notification must release its subscriptions."""

from unittest.mock import AsyncMock

import pytest
from starlette.websockets import WebSocketDisconnect

from app.api.routes.sessions import attention
from app.services.attention_nudges import UserStreamManager


@pytest.mark.asyncio
async def test_disconnect_while_sending_the_initial_notification(monkeypatch):
    manager = UserStreamManager()
    monkeypatch.setattr(attention, "user_stream_manager", manager)
    monkeypatch.setattr(attention, "decode_token", lambda _: "viewer")
    monkeypatch.setattr(attention, "bind_request_viewer", lambda _: None)

    class Socket:
        headers = {}
        cookies = {"access_token": "fixture"}
        accept = AsyncMock()
        send_json = AsyncMock(side_effect=WebSocketDisconnect(1006))

    socket = Socket()
    await attention.attention_ws(socket)
    await manager.publish("viewer", {"kind": "refresh"})
    socket.send_json.assert_awaited_once_with({"type": "connected"})
