"""The scope of a connector kind from its own configuration fields (``config.validate_config``). The installed provider
declares and validates them; a field of another or of no installed kind is refused."""

from __future__ import annotations

from dataclasses import replace

from ...ledger.errors import InvalidEvidenceRequestError
from .kinds import KINDS
from .provider_contract import CONNECTION_ID, BuiltInFields, ConnectorKind, ScopeFields


def refuse_foreign_fields(entry: ConnectorKind, fields: BuiltInFields) -> None:
    foreign = fields.names() - entry.fields.keys()
    if not foreign:
        return
    for other in KINDS.values():
        for name, refusal in other.refusals.items():
            if name in foreign:
                raise refusal()
    raise InvalidEvidenceRequestError()


def built_in_scope(kind: object, fields: BuiltInFields) -> ScopeFields:
    entry = KINDS.get(kind) if isinstance(kind, str) else None
    if entry is None or entry.configure is None:
        raise InvalidEvidenceRequestError()  # not installed, or without validation: never guessed as another kind
    refuse_foreign_fields(entry, fields)
    configured = entry.configure(fields)
    if entry.pinnable:
        pin = _connection_pin(fields.connection_id)
        return configured if pin is None else replace(configured, scope={**configured.scope, "connection_id": pin})
    if fields.connection_id not in (None, "") and configured.connection_id is None:
        raise InvalidEvidenceRequestError()
    return configured


def _connection_pin(raw: object) -> str | None:
    if raw is None or raw == "":
        return None
    if type(raw) is not str or not CONNECTION_ID.fullmatch(raw):
        raise InvalidEvidenceRequestError()
    return raw


__all__ = ["BuiltInFields", "built_in_scope", "refuse_foreign_fields"]
