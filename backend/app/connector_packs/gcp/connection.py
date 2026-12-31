"""Google Cloud: one named connection per service account, bound to projects."""

from __future__ import annotations

from app.services.named_connections.descriptor import (
    CASE_LOWER,
    UNSCOPED_SINGLE,
    Binding,
    ConnectorDescriptor,
    Field,
    UnitIncompleteError,
    present,
)


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _project_keys(tool_name: str, params: dict) -> tuple[str, ...]:
    project = _text(params.get("project_id"))
    return (project,) if project else ()


def _complete(config: dict) -> None:
    if not (present(config, "gcp_service_account_json") or present(config, "gcp_access_token")):
        raise UnitIncompleteError("connection_invalid",
                                  "An own GCP connection needs gcp_service_account_json or gcp_access_token.")


def _guard(config: dict) -> None:
    if not (_text(config.get("gcp_service_account_json")) or _text(config.get("gcp_access_token"))):
        raise UnitIncompleteError("named_connection_credential_unavailable", "its credential is not available.")


DESCRIPTOR = ConnectorDescriptor(
    connector="gcp",
    binding=Binding("project", "Projects", r"[A-Za-z][A-Za-z0-9-]{4,28}[A-Za-z0-9]", CASE_LOWER,
                    "project-id-1, project-id-2"),
    fields=(
        Field("gcp_region", "Region", placeholder="region"),
        Field("gcp_service_account_json", "Service account JSON", kind="secret"),
        Field("gcp_access_token", "Access token", kind="secret"),
    ),
    usable_field="gcp_region",
    default_usable_fields=("gcp_project_id", "gcp_service_account_json", "gcp_service_account_json_secret_ref",
                           "gcp_access_token", "gcp_access_token_secret_ref"),
    request_keys=_project_keys,
    request_params={"project_id": {
        "type": "string", "description": "Optional: the GCP project id; the call runs on its connection.",
    }},
    default_key_fields=("gcp_project_id",),
    unscoped=UNSCOPED_SINGLE,
    named_drops=("gcp_project_id",),
    tool_names=frozenset({"list_gcp_cloud_sql_instances", "get_gcp_cloud_sql_metrics"}),
    complete=_complete,
    runtime_guard=_guard,
)

__all__ = ["DESCRIPTOR"]
