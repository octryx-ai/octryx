"""Azure: one named connection per app registration, bound to subscriptions."""

from __future__ import annotations

import re

from app.services.named_connections.descriptor import (
    CASE_LOWER,
    UNSCOPED_SINGLE,
    Allowlist,
    Binding,
    ConnectorDescriptor,
    Field,
    UnitIncompleteError,
    require_fields,
)

_GUID = r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}"
_SUBSCRIPTION_IN_RESOURCE = re.compile(rf"/subscriptions/({_GUID})(/|$)", re.IGNORECASE)
_REQUIRED = ("azure_tenant_id", "azure_client_id", "azure_client_secret")
_GRAPH_PREFERRED = tuple(
    f"{prefix}_{name}"
    for prefix in ("outlook", "sharepoint")
    for name in ("access_token", "tenant_id", "client_id", "client_secret", "client_secret_secret_ref")
) + ("microsoft_graph_access_token", "azure_access_token")


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _subscription_keys(tool_name: str, params: dict) -> tuple[str, ...]:
    explicit = _text(params.get("subscription_id"))
    if explicit:
        return (explicit,)
    found = _SUBSCRIPTION_IN_RESOURCE.search(_text(params.get("resource_id")))
    return (found.group(1),) if found else ()


def _complete(config: dict) -> None:
    require_fields(config, *_REQUIRED)


def _guard(config: dict) -> None:
    if not all(_text(config.get(name)) for name in _REQUIRED):
        raise UnitIncompleteError("named_connection_credential_unavailable", "its credential is not available.")


DESCRIPTOR = ConnectorDescriptor(
    connector="azure",
    binding=Binding("subscription", "Subscriptions", _GUID, CASE_LOWER, "00000000-0000-0000-0000-000000000001"),
    fields=(
        Field("azure_tenant_id", "Tenant id", required=True),
        Field("azure_client_id", "Client id", required=True),
        Field("azure_client_secret", "Client secret", kind="secret", required=True),
    ),
    usable_field="azure_tenant_id",
    default_usable_fields=("azure_client_id",),
    request_keys=_subscription_keys,
    request_params={"subscription_id": {
        "type": "string", "description": "Optional: the Azure subscription id; the call runs on its connection.",
    }},
    allowlist=Allowlist("azure_subscription_ids", serves_unlisted=False),
    unscoped=UNSCOPED_SINGLE,
    named_drops=_GRAPH_PREFERRED,
    complete=_complete,
    runtime_guard=_guard,
)

__all__ = ["DESCRIPTOR"]
