"""The host types passed to native Knowledge adapters, and what a provider declares about its source kind. The host asks
the declaration; it knows no provider's fields, scope or connection itself."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ...ledger.errors import InvalidEvidenceRequestError
from .contract import SourceConnector

MAX_SCOPE_KEYS = 20
CONNECTION_ID = re.compile(r"^[A-Za-z0-9_-]{1,36}$")


@dataclass(frozen=True)
class BuildRequest:
    connection: Any
    row: Any
    transport: Any = None
    db: Any = None
    actor_id: str | None = None

    @property
    def scope(self) -> dict:
        return dict(self.row.scope or {})


@dataclass(frozen=True, slots=True)
class BuiltInFields:

    values: Mapping[str, object] = field(default_factory=dict)
    connection_id: object = None

    def get(self, name: str) -> object:
        return self.values.get(name)

    def names(self) -> frozenset[str]:
        return frozenset(name for name, value in self.values.items() if value is not None)


@dataclass(frozen=True, slots=True)
class ScopeFields:
    # A validated scope. ``linked`` holds the fields a kind validates against its linked connection at save.

    scope: dict[str, object]
    connection_id: str | None = None
    linked: dict[str, object] | None = None


@dataclass(frozen=True)
class ConnectorKind:
    kind: str
    build: Callable[[BuildRequest], SourceConnector]
    # Its scope items are read through named connections, and one of them may be pinned.
    pinnable: bool = False
    build_multi: Callable[..., SourceConnector] | None = None
    # Request body fields only this kind has: name -> (type, default or pydantic ``Field``).
    fields: Mapping[str, tuple[Any, Any]] = field(default_factory=dict, hash=False)
    # The error for one of its fields submitted for another kind, where a fixed code is promised.
    refusals: Mapping[str, Callable[[], Exception]] = field(default_factory=dict, hash=False)
    # The scope from the kind's own fields.
    configure: Callable[[BuiltInFields], ScopeFields] | None = None
    # Kinds configured through the generic admin objects, with a connection of their own (``custom_rest``).
    validate: Callable[[object, object], dict] | None = None
    resolve: Callable[[Any, str, dict], Awaitable[Any]] | None = None
    # The connection of the merged tool configuration; ``None`` when it is incomplete.
    connect: Callable[[dict], Any] | None = None
    # The connection of a source linked to one that is not routed by scope item (``None``: resolve it as unlinked).
    linked: Callable[[Any, str, dict, str], Awaitable[Any]] | None = None
    # The scope items a named connection is routed by, and the part of a scope that holds only some of them.
    items: Callable[[dict], tuple[str, ...]] | None = None
    narrow: Callable[[dict, set[str]], dict] | None = None
    # Whether a scope lies inside its connection's allowlist; a kind without this rule reads nothing.
    within: Callable[[dict, Any], bool] | None = None
    describe: Callable[[Any, Any], Awaitable[dict]] | None = None
    # Facts of the configured scope that every run report carries.
    run_facts: Callable[[dict], dict] | None = None
    # The routers that exist only for this kind, under the connectors and the Knowledge prefix. Loaded by the route
    # layer only, so reading a source never imports HTTP code.
    after_run: Callable[..., Any] | None = None
    connector_routes: Callable[[], Any] | None = None
    workspace_routes: Callable[[], Any] | None = None


def scope_keys(raw: object, pattern: re.Pattern[str], *, upper: bool) -> tuple[str, ...]:
    if not isinstance(raw, list | tuple) or not raw or len(raw) > MAX_SCOPE_KEYS:
        raise InvalidEvidenceRequestError()
    keys: list[str] = []
    for item in raw:
        if type(item) is not str:
            raise InvalidEvidenceRequestError()
        key = item.strip().upper() if upper else item.strip()
        if not pattern.fullmatch(key):
            raise InvalidEvidenceRequestError()
        keys.append(key)
    return tuple(dict.fromkeys(keys))


def within_allowlist(keys: tuple[str, ...], allowed: frozenset[str] | None, *, unlisted: bool) -> bool:
    # Every key is allowed; ``unlisted`` answers for a connection that names no allowlist.
    if allowed is None:
        return unlisted and bool(keys)
    return bool(keys) and all(str(key).upper() in allowed for key in keys)


__all__ = [
    "CONNECTION_ID",
    "BuildRequest",
    "BuiltInFields",
    "ConnectorKind",
    "ScopeFields",
    "scope_keys",
    "within_allowlist",
]
