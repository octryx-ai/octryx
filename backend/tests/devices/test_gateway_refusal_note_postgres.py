from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import db as db_core
from app.models import Session, User
from app.services.agent_gateway.contract import HEADER_GATEWAY_REASON, HEADER_GATEWAY_STATE
from app.services.model_gateway.inbound.refusal_note import note_refusal
from tests.alembic_model_parity_support import migrated_database, requires_postgres

pytestmark = requires_postgres

REASON = "data_classification_unresolved"
REFUSED = SimpleNamespace(status_code=403, headers={HEADER_GATEWAY_REASON: REASON, HEADER_GATEWAY_STATE: "denied"})
BOUND_S = 15


@pytest.fixture(scope="module")
def database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[object]:
    with migrated_database("postgresql", Path(tmp_path_factory.mktemp("refusal-note"))) as migrated:
        yield migrated


async def _chat(factory) -> str:
    async with factory() as db:
        name = f"note-{uuid.uuid4().hex[:8]}"
        user = User(username=name, email=f"{name}@octryx.invalid", password_hash="synthetic")
        db.add(user)
        await db.flush()
        chat = Session(user_id=user.id, metadata_={"device_turn_id": "t1", "pending": "held"})
        db.add(chat)
        await db.commit()
        return chat.id


async def _turn_completes(factory, chat_id: str, *, read: asyncio.Event, write_after: asyncio.Event | None,
                          hold_s: float) -> None:
    # The device turn's own path: an unlocked read, then the whole metadata written back through the ORM.
    async with factory() as db:
        chat = await db.get(Session, chat_id)
        read.set()
        if write_after is not None:
            await write_after.wait()
        chat.metadata_ = {**dict(chat.metadata_ or {}), "run_status": "completed"}
        await db.flush()
        await asyncio.sleep(hold_s)  # the turn's transaction keeps the row locked a while
        await db.commit()


async def _race(url: str, monkeypatch: pytest.MonkeyPatch, *, note_between_read_and_write: bool) -> Session:
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(db_core, "async_session_factory", factory)
    try:
        chat_id = await _chat(factory)
        read, noted = asyncio.Event(), asyncio.Event()

        async def note() -> None:
            await read.wait()
            await note_refusal(chat_id, REFUSED)
            noted.set()

        turn = _turn_completes(factory, chat_id, read=read, write_after=noted if note_between_read_and_write else None,
                               hold_s=0.0 if note_between_read_and_write else 0.5)
        await asyncio.wait_for(asyncio.gather(turn, note()), BOUND_S)  # no deadlock: both end within the bound
        async with factory() as db:
            return await db.get(Session, chat_id)
    finally:
        await engine.dispose()


@pytest.mark.parametrize("note_between_read_and_write", [False, True],
                         ids=["note-waits-for-the-turns-row-lock", "note-commits-between-the-turns-read-and-write"])
def test_a_refusal_note_and_a_device_turns_metadata_write_on_one_session_both_survive(
    database, monkeypatch, note_between_read_and_write,
):
    chat = asyncio.run(_race(database.url, monkeypatch, note_between_read_and_write=note_between_read_and_write))
    assert chat.metadata_ == {"device_turn_id": "t1", "pending": "held", "run_status": "completed"}
    assert (chat.gateway_refusal or {}).get("reason") == REASON and chat.gateway_refusal["turn_id"] == "t1"
