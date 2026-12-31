"""Remote tracker reads: no transaction is held while waiting, and only a usable answer is believed."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import SessionTransactionOrigin

from ...db.core import sqlite_transaction_connection

CODE_ANSWER_UNUSABLE = "tracker_answer_unusable"


async def caller_has_changes(db: AsyncSession) -> bool:
    # True also for a transaction the caller opened itself: ending it is the caller's decision.
    if db.new or db.dirty or db.deleted or db.in_nested_transaction():
        return True
    transaction = db.sync_session.get_transaction()
    if transaction is None:
        return False
    if transaction.origin != SessionTransactionOrigin.AUTOBEGIN:
        return True
    # Flushed rows and Core statements leave no trace in the session: only the database knows them.
    if db.get_bind().dialect.name == "sqlite":
        return await sqlite_transaction_connection(db) is not None
    if db.get_bind().dialect.name != "postgresql":
        return True
    return await db.scalar(select(func.pg_current_xact_id_if_assigned().is_not(None)))


async def release_for_read(db: AsyncSession | None) -> None:
    # A transaction with changes stays open and uncommitted. Committing an unwritten one stores nothing and, unlike a
    # rollback, does not expire the caller's loaded objects.
    if db is not None and not await caller_has_changes(db):
        await db.commit()


def answer_unusable() -> HTTPException:
    return HTTPException(status_code=409, detail={
        "state": "needs_configuration", "code": CODE_ANSWER_UNUSABLE,
        "message": "The tracker answered with a redirect, a login page or an unexpected body. Check the connection's "
                   "URL and credentials; nothing was changed."})


def rows_of(payload: Any, key: str) -> list[dict[str, Any]]:
    # A missing list is not an empty one: an empty listing closes work items.
    rows = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise answer_unusable()
    return rows


def answered_rows(response: httpx.Response, key: str) -> list[dict[str, Any]]:
    try:
        payload = response.json()
    except ValueError:
        raise answer_unusable() from None
    return rows_of(payload, key)


async def read_transitions(
    client: httpx.AsyncClient, issue_url: str, headers: dict[str, str]
) -> tuple[int, list[dict[str, Any]]]:
    try:
        response = await client.get(f"{issue_url}/transitions", headers=headers)
    except httpx.TooManyRedirects:
        raise answer_unusable() from None
    if response.status_code >= 400:
        return response.status_code, []
    return response.status_code, answered_rows(response, "transitions")


__all__ = ["CODE_ANSWER_UNUSABLE", "answer_unusable", "answered_rows", "caller_has_changes", "read_transitions",
           "release_for_read", "rows_of"]
