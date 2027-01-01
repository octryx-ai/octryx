"""The connector test opens the stored connector's own engine; an unknown connector is refused before any connection."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from app.services.database_tool.connector_engine import open_connector_engine
from app.services.database_tool_service import create_database_connector
from app.services.database_tool_service import test_database_connector as probe_connector
from tests.services.connectors.database_tool_service_support import _create_external_sqlite_db


@pytest.mark.asyncio
async def test_the_probe_reaches_the_stored_database(db, tmp_path):
    path = tmp_path / "orders.db"
    _create_external_sqlite_db(path, primary_tenant_id="acme")
    connector = await create_database_connector(
        db, {"name": "probe-orders", "db_type": "sqlite", "file_path": str(path)}
    )

    assert (await probe_connector(db, connector["id"]))["ok"] is True

    engine = await open_connector_engine(db, connector["id"])
    try:
        async with engine.connect() as conn:
            assert (await conn.execute(text("select count(*) from orders"))).scalar_one() == 3
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_an_unknown_connector_is_not_probed(db):
    with pytest.raises(HTTPException) as refused:
        await probe_connector(db, str(uuid.uuid4()))

    assert refused.value.status_code == 404
