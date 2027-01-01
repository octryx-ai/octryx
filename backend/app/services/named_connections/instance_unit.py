"""Connections of a connector with one URL per instance, bound to instance labels."""

from __future__ import annotations

from app.tool_contracts.connector_labels import CONNECTOR_LABELS

from .descriptor import (
    CASE_LOWER,
    UNSCOPED_SINGLE,
    Binding,
    ConnectorDescriptor,
    Field,
    UnitIncompleteError,
    require_fields,
)

INSTANCE_BINDING = Binding(
    "instance", "Instances", r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", CASE_LOWER, "instance-1, instance-2"
)
INSTANCE_PARAM = {"instance": {
    "type": "string",
    "description": "Optional: the instance (a label of its connection, e.g. prod-eu) to query.",
}}


def instance_keys(tool_name: str, params: dict) -> tuple[str, ...]:
    instance = params.get("instance")
    return (instance.strip(),) if isinstance(instance, str) and instance.strip() else ()


def instance_descriptor(connector: str, url_field: str, secret: str | None = None) -> ConnectorDescriptor:
    required = (url_field, secret) if secret else (url_field,)

    def complete(config: dict) -> None:
        require_fields(config, *required)

    def guard(config: dict) -> None:
        if not all(str(config.get(name) or "").strip() for name in required):
            raise UnitIncompleteError("named_connection_credential_unavailable",
                                      "its URL or token is not available.")

    fields = [Field(url_field, f"{CONNECTOR_LABELS[connector]} URL", kind="url", required=True)]
    if secret:
        fields.append(Field(secret, "API token", kind="secret", required=True))
    return ConnectorDescriptor(
        connector=connector,
        binding=INSTANCE_BINDING,
        fields=tuple(fields),
        usable_field=url_field,
        request_keys=instance_keys,
        request_params=INSTANCE_PARAM,
        unscoped=UNSCOPED_SINGLE,
        complete=complete,
        runtime_guard=guard,
        testable=False,
    )


__all__ = ["INSTANCE_BINDING", "INSTANCE_PARAM", "instance_descriptor", "instance_keys"]
