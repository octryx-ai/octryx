"""Canonical database runtime module."""

from __future__ import annotations

import asyncio
import weakref
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import Engine, event, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import AsyncAdaptedQueuePool, NullPool

from ..config import get_settings
from ..orm import Base
from .sqlite import SQLITE_WAL_JOURNAL_SIZE_LIMIT_BYTES, startup_db_lock

settings = get_settings()
_INIT_DB_LOCK = asyncio.Lock()

_is_sqlite = settings.database_url.startswith("sqlite")

async_engine = create_async_engine(
    settings.database_url,
    echo=False,  # SQL query logging is too noisy; use sqlalchemy.engine logger level if needed
    future=True,
    connect_args={"timeout": 60} if _is_sqlite else {},
    # A Postgres restart leaves dead pooled connections; check each on checkout instead of failing the request.
    pool_pre_ping=not _is_sqlite,
    **({} if _is_sqlite else {"pool_size": settings.db_pool_size, "max_overflow": settings.db_max_overflow,
                              "pool_timeout": settings.db_pool_timeout}),
)

async_session_factory = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# A write that must commit apart from its caller (the secret-access audit row) never borrows a second connection from
# the caller's pool: once callers hold every slot, they would all wait for each other. Its own small pool is bounded
# too, and its holders release a slot after one short insert.
_INDEPENDENT_POOL_SIZE = 2
_INDEPENDENT_MAX_OVERFLOW = 2
_independent_engines: weakref.WeakKeyDictionary[Engine, AsyncEngine] = weakref.WeakKeyDictionary()


def independent_write_engine(engine: AsyncEngine) -> AsyncEngine:
    independent = _independent_engines.get(engine.sync_engine)
    if independent is not None:
        return independent
    sqlite = engine.dialect.name == "sqlite"
    if isinstance(engine.pool, NullPool):
        # A caller without a pool opens a connection per checkout, so there are no slots to exhaust.
        pool: dict[str, Any] = {"poolclass": NullPool}
    else:
        pool = {"poolclass": AsyncAdaptedQueuePool, "pool_size": _INDEPENDENT_POOL_SIZE,
                "max_overflow": _INDEPENDENT_MAX_OVERFLOW, "pool_timeout": settings.db_pool_timeout,
                "pool_pre_ping": not sqlite}
    independent = create_async_engine(engine.url, connect_args={"timeout": 60} if sqlite else {}, **pool)
    configure_sqlite_connections(independent)
    _independent_engines[engine.sync_engine] = independent
    # It lives as long as its caller's engine: a pooled connection left open would outlive the caller's dispose (at
    # shutdown, or before a database is dropped).
    event.listen(engine.sync_engine, "engine_disposed", _dispose_independent_engine)
    return independent


def _dispose_independent_engine(engine: Engine) -> None:
    independent = _independent_engines.pop(engine, None)
    if independent is not None:
        independent.sync_engine.dispose()


def _configure_sqlite(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=60000")
    cursor.execute(f"PRAGMA journal_size_limit={SQLITE_WAL_JOURNAL_SIZE_LIMIT_BYTES}")
    cursor.close()


async def sqlite_transaction_connection(db: AsyncSession) -> AsyncConnection | None:
    # Reuse the active SQLite transaction for a savepoint instead of contending with our own write lock.
    if db.get_bind().dialect.name != "sqlite" or not db.in_transaction():
        return None
    connection = await db.connection()
    raw = await connection.get_raw_connection()
    return connection if raw.driver_connection.in_transaction else None


async def ensure_savepoint_transaction(db: AsyncSession) -> None:
    # SQLite can defer BEGIN past a first SAVEPOINT, making RELEASE commit the outer work.
    if db.get_bind().dialect.name == "sqlite":
        connection = await db.connection()
        raw = await connection.get_raw_connection()
        if not raw.driver_connection.in_transaction:
            await connection.exec_driver_sql("BEGIN IMMEDIATE")


def configure_sqlite_connections(engine: AsyncEngine) -> None:
    # SQLite enforces foreign keys only on a connection that turned them on: every engine sets them per connection.
    if engine.dialect.name == "sqlite" and not event.contains(engine.sync_engine, "connect", _configure_sqlite):
        event.listen(engine.sync_engine, "connect", _configure_sqlite)


configure_sqlite_connections(async_engine)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Fill gaps only: the schema comes from ``alembic upgrade head``, which every deployment runs before the API
    (Kubernetes: the migrate init container; octryx-docker: service ``migrate``)."""
    async with startup_db_lock(_INIT_DB_LOCK, is_sqlite=_is_sqlite, database_url=settings.database_url):
        from .. import models as _models  # noqa: F401

        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(_create_missing_indexes)


def _create_missing_indexes(sync_conn) -> None:
    # Collect names of indexes already present in the database.
    existing_indexes = set()
    if _is_sqlite:
        result = sync_conn.execute(text("SELECT name FROM sqlite_master WHERE type='index'"))
    else:
        result = sync_conn.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'"))
    for row in result.fetchall():
        existing_indexes.add(row[0])
    for table in Base.metadata.sorted_tables:
        # Use actual DB columns to avoid attempting to create
        # indexes on columns the database does not have.
        if _is_sqlite:
            pragma_rows = sync_conn.execute(text(f"PRAGMA table_info({table.name})")).fetchall()
            actual_col_names = {row[1] for row in pragma_rows}
        else:
            col_rows = sync_conn.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = :tbl"
            ), {"tbl": table.name}).fetchall()
            actual_col_names = {row[0] for row in col_rows}
        preparer = sync_conn.dialect.identifier_preparer
        for index in table.indexes:
            # The DDL emitter truncates names beyond max_identifier_length
            # (63 on PostgreSQL) to a hash-suffixed form; compare against
            # that rendered name too, or the index looks missing forever.
            rendered_name = preparer.format_index(index).strip('"')
            if index.name in existing_indexes or rendered_name in existing_indexes:
                continue
            if not {c.name for c in index.columns}.issubset(actual_col_names):
                continue
            index.create(bind=sync_conn, checkfirst=False)
