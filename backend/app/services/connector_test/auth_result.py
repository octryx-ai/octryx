"""Connection-test results for refused or incomplete credentials, shared by the probes of the auth-mode connectors."""

from __future__ import annotations

from typing import Any

from ..connector_auth.atlassian import resolve_credential
from ..connector_auth.atlassian_modes import SCHEME_OIDC, AtlassianAuthConfigError
from ..connector_auth.atlassian_validation import auth_failure_hint, validate_auth_config
from ..connector_auth.oidc_client_credentials import CODE_CONNECTOR_UNAUTHORIZED, OidcTokenError
from .failure import http_status_failure


def auth_problem(connector: str, config: dict[str, Any]) -> dict[str, Any] | None:
    try:
        validate_auth_config(connector, config)
    except AtlassianAuthConfigError as exc:
        return {"ok": False, "summary": str(exc)}
    return None


def auth_failure(service: str, connector: str, status_code: int, config: dict[str, Any]) -> dict[str, Any]:
    result = http_status_failure(service, status_code)
    if status_code in (401, 403):
        hint = auth_failure_hint(connector, config)
        result["summary"] = f"{result['summary']} {hint}"
        result["auth_hint"] = hint
        credential = resolve_credential(connector, config)
        if credential is not None and credential.scheme == SCHEME_OIDC:
            result["auth_code"] = CODE_CONNECTOR_UNAUTHORIZED
    return result


def token_failure(service: str, error: OidcTokenError) -> dict[str, Any]:
    return {"ok": False, "summary": f"{service}: {error}", "auth_code": error.code, "auth_hint": str(error)}


__all__ = ["auth_failure", "auth_problem", "token_failure"]
