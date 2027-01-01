"""Opening a chat's live channel (``session_contracts.live_stream``): access, subscription, then the missed offers."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import WebSocket
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.websockets import WebSocketDisconnect

from ...models import Session
from ...time_utils import ensure_utc
from ..session_contracts.live_stream import SessionStreamManager, session_stream_manager
from ..session_contracts.run_state import RUN_STATUS_IN_PROGRESS, get_session_run_status
from ..workspace_access.access_decision import active_identity
from .api import resolve_session_stream_access
from .stream_resync import resume_position

_RUN_STARTED_AT_KEYS = ("run_started_at", "current_turn_started_at")


def session_run_started_at(session: Session | None) -> datetime | None:
    if session is None:
        return None
    metadata = dict(session.metadata_ or {})
    for key in _RUN_STARTED_AT_KEYS:
        parsed = _parse_metadata_datetime(metadata.get(key))
        if parsed is not None:
            return parsed
    return None


def _parse_metadata_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return ensure_utc(value)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return ensure_utc(datetime.fromisoformat(value.strip().replace("Z", "+00:00")))
    except ValueError:
        return None


async def _replay_offers(db: AsyncSession, session_id: str, websocket: WebSocket, cursor: str) -> None:
    from octryx_workflow import Delivery

    from ..devices.jobs_channel import EVENT_TYPE
    from ..devices.turn_offers import OFFER_STREAM, replay_turn_offers

    cursor = await resume_position(db, session_id, cursor, websocket.query_params.get("afterEventId"))
    offers = await replay_turn_offers(db, session_id, after=cursor)
    events = (Delivery(item["eventId"], item["cursor"], item) for item in offers)

    async def send(event: Delivery) -> None:
        await websocket.send_json({**event.payload, "type": EVENT_TYPE, "sessionId": session_id})

    synced = await OFFER_STREAM.replay(cursor, events, send)
    if websocket.query_params.get("ack") == "1":
        await websocket.send_json({"type": "offers_synced", "cursor": synced})


async def serve_session_stream_websocket(*, db: AsyncSession, session_id: str, websocket: WebSocket) -> None:
    token = str(websocket.query_params.get("token") or "").strip()
    access_decision = await resolve_session_stream_access(db=db, session_id=session_id, token=token)
    if not access_decision.allowed:
        await websocket.close(code=1008, reason=access_decision.reason)
        return
    if not access_decision.user_id or not await active_identity(db, access_decision.user_id):
        await websocket.close(code=1008, reason="Session not found")
        return
    from ..devices.turn_offers import parse_cursor

    after = websocket.query_params.get("after")  # the last ``cursor`` this chat saw; absent: nothing to resume
    cursor = parse_cursor(after) if after is not None else None
    if after is not None and cursor is None:
        await websocket.close(code=1008, reason="stream_cursor_invalid")
        return

    session = await db.get(Session, session_id)
    if session is not None:
        session_status = str(session.status or "").strip().lower()
        if session_status == "running" or get_session_run_status(session) == RUN_STATUS_IN_PROGRESS:
            await session_stream_manager.mark_run_started(session_id, started_at=session_run_started_at(session))
    try:
        await session_stream_manager.connect(session_id, websocket)
        if cursor is not None:
            # Subscribed first: an event committed meanwhile may arrive twice (same ``eventId``), never not at all.
            await _replay_offers(db, session_id, websocket, cursor)
        # No query follows the handshake. Release the connection before an idle client can hold it.
        await db.close()
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await session_stream_manager.disconnect(session_id, websocket)


__all__ = [
    "SessionStreamManager",
    "serve_session_stream_websocket",
    "session_run_started_at",
    "session_stream_manager",
]
