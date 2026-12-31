"""Validation of a connector's per-Workspace configuration. Values are refused, never cleaned up; a scope must fit the
connection's allowlist."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .....models.project.knowledge_source_sync import (
    CONNECTOR_STATE_ACTIVE,
    CONNECTOR_STATE_PAUSED,
    DEFAULT_SCHEDULE_INTERVAL_MINUTES,
    storable_kind,
)
from ...ledger.errors import InvalidEvidenceRequestError
from ..scope import normalize_products, normalize_version
from .config_fields import BuiltInFields, built_in_scope
from .kinds import KINDS

MAX_ITEMS_PER_RUN = 500
DEFAULT_ITEMS_PER_RUN = 100
MIN_SCHEDULE_INTERVAL_MINUTES = 15
MAX_SCHEDULE_INTERVAL_MINUTES = 7 * 24 * 60

_CONNECTOR_KEY = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


@dataclass(frozen=True, slots=True)
class ConnectorConfig:
    connector_key: str
    kind: str
    scope: dict[str, object]
    products: tuple[str, ...]
    version: str | None
    max_items_per_run: int
    state: str
    schedule_enabled: bool = False
    schedule_interval_minutes: int = DEFAULT_SCHEDULE_INTERVAL_MINUTES
    # git_repository linked to a connection (the source's ``connection_id``): its git fields are validated against
    # that connection's host at save (``service.configure_connector``), ``scope`` holds them until then.
    connection_id: str | None = None
    git_fields: dict[str, object] | None = None


def validate_config(
    *,
    connector_key: object,
    kind: object,
    products: object = None,
    version: object = None,
    max_items_per_run: object = None,
    state: object = None,
    schedule_enabled: object = None,
    schedule_interval_minutes: object = None,
    connection_id: object = None,
    **own_fields: object,
) -> ConnectorConfig:
    # ``own_fields`` are the kind's own (``ConnectorKind.fields``); any other name with a value is refused.
    if type(connector_key) is not str or not _CONNECTOR_KEY.fullmatch(connector_key):
        raise InvalidEvidenceRequestError()
    entry = KINDS.get(kind) if storable_kind(kind) else None
    if entry is None or entry.kind != kind:
        raise InvalidEvidenceRequestError()
    shared = {"products": products, "version": version, "max_items_per_run": max_items_per_run, "state": state,
              "schedule_enabled": schedule_enabled, "schedule_interval_minutes": schedule_interval_minutes}
    fields = BuiltInFields(own_fields, connection_id)
    if entry.validate is not None:
        # A kind configured through the generic objects (``custom_rest``): no other kind's field applies to it.
        if connection_id is not None or fields.names() - entry.fields.keys():
            raise InvalidEvidenceRequestError()
        return _finish(connector_key, entry.kind, entry.validate(fields.get("scope"), fields.get("mapping")), **shared)
    configured = built_in_scope(kind, fields)
    return _finish(connector_key, entry.kind, configured.scope, **shared, connection_id=configured.connection_id,
                   git_fields=configured.linked)


def _finish(
    connector_key: str, kind: str, scope: dict[str, object], *, products: object, version: object,
    max_items_per_run: object, state: object, schedule_enabled: object, schedule_interval_minutes: object,
    connection_id: str | None = None, git_fields: dict[str, object] | None = None,
) -> ConnectorConfig:
    limit = DEFAULT_ITEMS_PER_RUN if max_items_per_run is None else max_items_per_run
    if type(limit) is not int or not 1 <= limit <= MAX_ITEMS_PER_RUN:
        raise InvalidEvidenceRequestError()
    run_state = CONNECTOR_STATE_ACTIVE if state is None else state
    if run_state not in (CONNECTOR_STATE_ACTIVE, CONNECTOR_STATE_PAUSED):
        raise InvalidEvidenceRequestError()
    enabled = False if schedule_enabled is None else schedule_enabled
    interval = DEFAULT_SCHEDULE_INTERVAL_MINUTES if schedule_interval_minutes is None else schedule_interval_minutes
    if type(enabled) is not bool or type(interval) is not int:
        raise InvalidEvidenceRequestError()
    if not MIN_SCHEDULE_INTERVAL_MINUTES <= interval <= MAX_SCHEDULE_INTERVAL_MINUTES:
        raise InvalidEvidenceRequestError()
    scope_products = normalize_products(products)
    scope_version = normalize_version(version)
    if scope_version is not None and not scope_products:
        # A version is always the version of a product, as for uploads.
        raise InvalidEvidenceRequestError()
    return ConnectorConfig(
        connector_key=connector_key,
        kind=kind,
        scope=scope,
        products=scope_products,
        version=scope_version,
        max_items_per_run=limit,
        state=run_state,
        schedule_enabled=enabled,
        schedule_interval_minutes=interval,
        connection_id=connection_id,
        git_fields=git_fields,
    )


__all__ = ["MAX_SCHEDULE_INTERVAL_MINUTES", "MIN_SCHEDULE_INTERVAL_MINUTES", "ConnectorConfig", "validate_config"]
