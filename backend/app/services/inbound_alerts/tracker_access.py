"""The tracker connection the change readers read through; the platform runtime says how one is opened."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager
from typing import Any, Protocol

import httpx
from sqlalchemy.ext.asyncio import AsyncSession


class TrackerAccess(Protocol):
    @property
    def base_url(self) -> str: ...

    @property
    def config(self) -> Mapping[str, Any]: ...

    @property
    def headers(self) -> dict[str, str]: ...

    def client(self, **options: Any) -> AbstractAsyncContextManager[httpx.AsyncClient]: ...


# (db, project_id) -> the Workspace's authenticated, egress-bound connection; None: not configured.
OpenTrackerAccess = Callable[[AsyncSession, str | None], Awaitable[TrackerAccess | None]]


__all__ = ["OpenTrackerAccess", "TrackerAccess"]
