"""Admin list, create and update of managed database connectors; removal lives in ``lifecycle``."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...models import DatabaseConnector
from .admin_rules import (
    _effective_connector_config,
    _ensure_connector_name_available,
    _load_connector,
    _load_connector_with_tools,
    _normalize_database_type,
    _update_connector_config,
    _validate_connector_config,
)
from .common import serialize_database_connector
from .health import database_health_rows


async def list_database_connectors(db: AsyncSession) -> list[dict[str, Any]]:
    from ..connector_health.service import serialize_connector_health

    rows = (
        (
            await db.execute(
                select(DatabaseConnector)
                .options(selectinload(DatabaseConnector.query_tools))
                .order_by(DatabaseConnector.name.asc())
            )
        )
        .scalars()
        .all()
    )
    # The card shows the stored result of a real check, never a constant "Connected".
    health = await database_health_rows(db)
    return [
        {**serialize_database_connector(connector), "health": serialize_connector_health(health.get(connector.id))}
        for connector in rows
    ]


async def create_database_connector(db: AsyncSession, payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Connector name is required")
    db_type = _normalize_database_type(payload.get("db_type") or "postgresql")
    _validate_connector_config(db_type=db_type, config=_effective_connector_config(None, payload))
    await _ensure_connector_name_available(db, name=name)
    connector = DatabaseConnector(
        project_id=str(payload.get("project_id") or "").strip() or None,
        name=name,
        description=str(payload.get("description") or "").strip() or None,
        db_type=db_type,
        is_active=bool(payload.get("is_active", True)),
        connection_config={},
    )
    db.add(connector)
    await db.flush()
    await _update_connector_config(db, connector=connector, payload=payload)
    await db.commit()
    refreshed = await _load_connector_with_tools(db, connector.id)
    return serialize_database_connector(refreshed)


async def update_database_connector(db: AsyncSession, connector_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    connector = await _load_connector(db, connector_id)
    next_name = str(payload.get("name") or connector.name).strip()
    if not next_name:
        raise HTTPException(status_code=400, detail="Connector name is required")
    next_db_type = _normalize_database_type(payload.get("db_type") or connector.db_type)
    _validate_connector_config(db_type=next_db_type, config=_effective_connector_config(connector, payload))
    await _ensure_connector_name_available(db, name=next_name, existing_connector_id=connector.id)
    if "name" in payload:
        connector.name = next_name
    if "description" in payload:
        connector.description = str(payload.get("description") or "").strip() or None
    if "db_type" in payload:
        connector.db_type = next_db_type
    if "project_id" in payload:
        connector.project_id = str(payload.get("project_id") or "").strip() or None
    if "is_active" in payload:
        connector.is_active = bool(payload.get("is_active"))
    await _update_connector_config(db, connector=connector, payload=payload)
    await db.commit()
    refreshed = await _load_connector_with_tools(db, connector.id)
    return serialize_database_connector(refreshed)
