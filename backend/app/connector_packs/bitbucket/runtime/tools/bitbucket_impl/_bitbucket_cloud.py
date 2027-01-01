"""Bitbucket Cloud (bitbucket.org, REST API 2.0) behind the Bitbucket tools."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from app.tools.context import ToolContext

from ...services.git_credentials.bitbucket import CloudCredentialError, cloud_account
from ...services.outbound_egress import CONNECTION_BITBUCKET, confirms_write, egress_transport, is_read_method
from .cloud_errors import CloudApiError

DEPLOYMENT_FIELD = "bitbucket_deployment"
DEPLOYMENT_CLOUD = "cloud"
API_BASE = "https://api.bitbucket.org/2.0"
WEB_BASE = "https://bitbucket.org"
TIMEOUT_SECONDS = 30
MAX_ERROR_CHARS = 300
WRITE_UNCONFIRMED = ("Bitbucket Cloud did not confirm the write, which may have been carried out. Check it before "
                     "sending it again.")


def cloud_failure(error: CloudApiError) -> dict[str, Any]:
    return {"error": error.message, "status_code": error.status, "deployment": DEPLOYMENT_CLOUD}


def is_cloud(config: dict[str, Any] | None) -> bool:
    return str((config or {}).get(DEPLOYMENT_FIELD) or "").strip().lower() == DEPLOYMENT_CLOUD


def cloud_context(context: ToolContext) -> bool:
    return is_cloud(getattr(context, "project_config", None))


def repo_path(workspace: str, slug: str) -> str:
    return f"/repositories/{quote(workspace.strip().lower(), safe='')}/{quote(slug.strip().lower(), safe='')}"


def clone_url(workspace: str, slug: str) -> str:
    return f"{WEB_BASE}/{workspace.strip().lower()}/{slug.strip().lower()}.git"


def web_url(workspace: str, slug: str) -> str:
    return f"{WEB_BASE}/{workspace.strip().lower()}/{slug.strip().lower()}"


async def cloud_credentials(context: ToolContext) -> tuple[str, str]:
    try:
        return await cloud_account(context)
    except CloudCredentialError as error:
        raise CloudApiError(0, str(error)) from None


def _transport() -> httpx.AsyncBaseTransport:
    return egress_transport(CONNECTION_BITBUCKET)


def _error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        body = None
    error = body.get("error") if isinstance(body, dict) else None
    message = str(error.get("message") or "") if isinstance(error, dict) else ""
    return (message or f"Bitbucket Cloud answered HTTP {response.status_code}.")[:MAX_ERROR_CHARS]


async def cloud_request(
    context: ToolContext,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
) -> Any:
    from ._bitbucket_write_gate import require_rest_write_allowed

    await require_rest_write_allowed(context, method, path)
    auth = await cloud_credentials(context)
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False, transport=_transport()) as client:
        response = await client.request(
            method, f"{API_BASE}{path}", params=params, json=payload, auth=auth,
            headers={"Accept": "application/json"},
        )
    if response.status_code >= 400:
        from ..connectors.common import log_refusal

        log_refusal(CONNECTION_BITBUCKET, method, f"{API_BASE}{path}", response)
        raise CloudApiError(response.status_code, _error_text(response))
    if not is_read_method(method) and not confirms_write(response):
        raise CloudApiError(response.status_code, WRITE_UNCONFIRMED)
    if not response.content:
        return {}
    try:
        return response.json()
    except ValueError:
        raise CloudApiError(response.status_code, "Bitbucket Cloud answered without JSON.") from None


__all__ = [
    "API_BASE",
    "DEPLOYMENT_CLOUD",
    "DEPLOYMENT_FIELD",
    "WEB_BASE",
    "CloudApiError",
    "clone_url",
    "cloud_context",
    "cloud_failure",
    "cloud_credentials",
    "cloud_request",
    "is_cloud",
    "repo_path",
    "web_url",
]
