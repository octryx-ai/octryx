"""Only a uniquely installed documentation provider may resolve a publication target."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.connector_registry import provider_modules, providers

from ....models import WorkflowRun

MODE_CREATE = "create"


def _selected() -> tuple[str, ModuleType | None]:
    candidates = provider_modules(point="workflow.documentation")
    return next(iter(candidates.items())) if len(candidates) == 1 else ("", None)


PROVIDER, _adapter = _selected()
PROVIDER_LABEL = providers()[PROVIDER].label if _adapter else "the documentation provider"
SPACE_SETTING = _adapter.SPACE_SETTING if _adapter else None
CONNECTION_MISSING = _adapter.CONNECTION_MISSING if _adapter else "no_documentation_connection"


def provider_installed() -> bool:
    return _adapter is not None and PROVIDER in providers() and _selected() == (PROVIDER, _adapter)


@dataclass(frozen=True, slots=True)
class ServedPage:
    connection_id: str
    name: str
    instance: str
    config: dict[str, Any] = field(repr=False)


class ConnectionUnavailableError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def adapter() -> ModuleType:
    if _adapter is None or not provider_installed():
        raise ConnectionUnavailableError("connector_not_installed")
    return _adapter


async def served_page(db: AsyncSession, run: WorkflowRun, space_key: str) -> ServedPage:
    return await adapter().serve(db, run, space_key)


def _space_allowed(config: dict[str, Any], space_key: str) -> bool:
    return provider_installed() and adapter().space_allowed(config, space_key)
