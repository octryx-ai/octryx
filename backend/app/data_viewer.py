"""The viewer the current code reads the database for: a person, or audited platform maintenance. Imports nothing of the
app: the read filter below the models (``orm/read_filter``) and the services above them share this one state."""

from __future__ import annotations

from collections.abc import Awaitable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import TypeVar
from weakref import WeakSet

T = TypeVar("T")


class RequestScope:
    # A request's viewer ends with its response: work the request leaves running reads as nobody unless it declares
    # its own viewer.
    def __init__(self) -> None:
        self.closed = False


@dataclass(frozen=True)
class Viewer:
    user_id: str | None
    scope: RequestScope | None = field(default=None, compare=False, repr=False)
    # A Workspace-bound API key: every other Workspace is hidden like a foreign private one.
    workspace_id: str | None = None


@dataclass(frozen=True)
class PlatformMaintenance:
    reason: str
    caller: str
    # The database sessions that read under it; they forget its rows when it ends (read_filter).
    sessions: WeakSet = field(default_factory=WeakSet, compare=False, repr=False)


DataViewer = Viewer | PlatformMaintenance
_DATA_VIEWER: ContextVar[DataViewer | None] = ContextVar("data_viewer", default=None)
_REQUEST_SCOPE: ContextVar[RequestScope | None] = ContextVar("data_viewer_request_scope", default=None)


class ViewerNotSetError(RuntimeError):
    def __init__(self, tables: list[str]) -> None:
        super().__init__(
            "Workspace-bound read without a data viewer (tables: " + ", ".join(sorted(tables)) + "); "
            "run it under as_viewer(user_id) or platform_maintenance(reason)")


def current_viewer() -> DataViewer | None:
    viewer = _DATA_VIEWER.get()
    if isinstance(viewer, Viewer) and viewer.scope is not None and viewer.scope.closed:
        return None
    return viewer


def set_viewer(viewer: DataViewer | None) -> Token:
    return _DATA_VIEWER.set(viewer)


def reset_viewer(token: Token) -> None:
    _DATA_VIEWER.reset(token)


def bind_request_viewer(user_id: str | None, *, workspace_id: str | None = None) -> Viewer:
    viewer = Viewer(str(user_id) if user_id else None, scope=_REQUEST_SCOPE.get(), workspace_id=workspace_id or None)
    _DATA_VIEWER.set(viewer)
    return viewer


@contextmanager
def request_scope() -> Iterator[RequestScope]:
    scope = RequestScope()
    scope_token, viewer_token = _REQUEST_SCOPE.set(scope), _DATA_VIEWER.set(None)
    try:
        yield scope
    finally:
        scope.closed = True
        _DATA_VIEWER.reset(viewer_token)
        _REQUEST_SCOPE.reset(scope_token)


@contextmanager
def as_viewer(user_id: str | None) -> Iterator[Viewer]:
    # None reads as anonymous: every private Workspace is hidden.
    viewer = Viewer(str(user_id) if user_id else None)
    token = _DATA_VIEWER.set(viewer)
    try:
        yield viewer
    finally:
        _DATA_VIEWER.reset(token)


def background_viewer() -> DataViewer | None:
    # For work that outlives the request: the same person, without the request's lifetime.
    viewer = current_viewer()
    return Viewer(viewer.user_id, workspace_id=viewer.workspace_id) if isinstance(viewer, Viewer) else viewer


@contextmanager
def reading_as(viewer: DataViewer | None) -> Iterator[None]:
    token = _DATA_VIEWER.set(viewer)
    try:
        yield
    finally:
        _DATA_VIEWER.reset(token)


async def run_as(viewer: DataViewer | None, work: Awaitable[T]) -> T:
    # Work that outlives the request takes background_viewer() or a person's Viewer, never the request's own viewer,
    # which ends with the response.
    with reading_as(viewer):
        return await work


__all__ = [
    "DataViewer", "PlatformMaintenance", "RequestScope", "Viewer", "ViewerNotSetError", "as_viewer",
    "background_viewer", "bind_request_viewer", "current_viewer", "reading_as", "request_scope", "reset_viewer",
    "run_as", "set_viewer",
]
