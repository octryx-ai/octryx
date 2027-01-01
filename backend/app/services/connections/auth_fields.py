"""Which sign-in kind each access field belongs to, and which fields a kind requires."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.connector_registry import provider_modules, providers, resolve

from ..named_connections.descriptor import ConnectorDescriptor
from ..named_connections.grants import has_credentials
from ..secret import secret_ref_field_name

KindFields = dict[str, tuple[frozenset[str], frozenset[str]]]  # kind -> (required, optional)
KIND_TOKEN = "token"
KIND_NONE = "none"
PUBLIC_TYPES = frozenset(k for k, p in provider_modules("policy", point="tools.policy").items()
                         if getattr(p, "PUBLIC_READ", False))
CODE_LEVEL_REQUIRES_CREDENTIALS = "agent_tools_level_requires_credentials"


def kind_fields(connector: str) -> KindFields | None:
    spec = providers().get(connector)
    if spec and spec.auth_fields:
        return resolve(spec.auth_fields)()
    return None


def _mode_specific(table: KindFields) -> frozenset[str]:
    return frozenset(name for required, optional in table.values() for name in (*required, *optional))


def field_kinds(descriptor: ConnectorDescriptor, kinds: list[str], mode_field: str | None) -> dict[str, dict]:
    table = kind_fields(descriptor.connector)
    specific = _mode_specific(table) if table else frozenset()
    result = {}
    for item in descriptor.fields:
        if item.name in specific:
            applies = [kind for kind in kinds if item.name in (*table[kind][0], *table[kind][1])]
            required = any(item.name in table[kind][0] for kind in applies)
        elif item.secret and KIND_NONE in kinds:
            applies, required = [kind for kind in kinds if kind != KIND_NONE], item.required
        else:
            applies = list(kinds)
            required = item.required or (table is not None and item.name in (descriptor.usable_field, mode_field))
        result[item.name] = {"auth_kinds": applies, "required": required}
    return result


def _present(config: Mapping[str, Any], name: str) -> bool:
    return any(config.get(key) not in (None, "", [], {}) for key in (name, secret_ref_field_name(name)))


def chosen_kind(descriptor: ConnectorDescriptor, kinds: list[str], mode_field: str | None,
                config: Mapping[str, Any], explicit: object = None) -> object:
    if mode_field:
        return config.get(mode_field)
    if explicit is not None:
        return explicit
    if KIND_NONE in kinds and not has_credentials(descriptor.connector, config):
        return KIND_NONE
    return kinds[0] if kinds else None


def missing_required(descriptor: ConnectorDescriptor, kinds: list[str], mode_field: str | None,
                     config: Mapping[str, Any], chosen: object = None) -> list[str]:
    chosen = chosen if chosen is not None else chosen_kind(descriptor, kinds, mode_field, config)
    fields = field_kinds(descriptor, kinds, mode_field)
    return [name for name, entry in fields.items()
            if entry["required"] and chosen in entry["auth_kinds"] and not _present(config, name)]


__all__ = [
    "CODE_LEVEL_REQUIRES_CREDENTIALS",
    "KIND_NONE",
    "KIND_TOKEN",
    "PUBLIC_TYPES",
    "chosen_kind",
    "field_kinds",
    "kind_fields",
    "missing_required",
]
