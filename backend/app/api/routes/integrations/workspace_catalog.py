"""Settings › Workspace › Integration catalog: the integrations this installation ships, enabled per Workspace."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....services.auth import get_current_user
from ....services.integration_catalog.errors import CatalogError
from ....services.integration_catalog.service import (
    Change,
    configure_integration,
    list_catalog,
    read_integration,
    remove_integration,
)

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/integration-catalog", tags=["integration-catalog"])

_MAX_REVISION = 2**31 - 1


# Enabling needs manifest_digest and permissions exactly as the reviewed manifest shows them. Changing a configured
# integration needs its entry_id as expected_id.
class CatalogEntryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool
    expected_revision: Annotated[StrictInt, Field(ge=0, le=_MAX_REVISION)]
    expected_id: str | None = Field(default=None, max_length=36)
    settings: dict[str, Any] | None = Field(default=None, max_length=50)
    manifest_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    permissions: list[Annotated[str, Field(max_length=80)]] | None = Field(default=None, max_length=50)


@contextmanager
def _refusals() -> Iterator[None]:
    try:
        yield
    except CatalogError as error:
        raise HTTPException(status_code=error.status, detail=error.detail()) from None


@router.get("")
async def get_catalog(workspace_id: str, user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {"items": await list_catalog(db, user, workspace_id)}


@router.get("/{key}")
async def get_catalog_entry(workspace_id: str, key: str, user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    with _refusals():
        return await read_integration(db, user, workspace_id, key)


@router.put("/{key}")
async def put_catalog_entry(workspace_id: str, key: str, body: CatalogEntryUpdate,
                            user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    with _refusals():
        return await configure_integration(db, user, workspace_id, key, Change(**body.model_dump()))


@router.delete("/{key}")
async def delete_catalog_entry(workspace_id: str, key: str, expected_id: str = Query(max_length=36),
                               expected_revision: int = Query(ge=1, le=_MAX_REVISION),
                               user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    with _refusals():
        await remove_integration(db, user, workspace_id, key, expected_id=expected_id,
                                 expected_revision=expected_revision)
    return {"key": key, "removed": True}


__all__ = ["router"]
