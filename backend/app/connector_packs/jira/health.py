"""Jira probes: the connection test and the projects the account can see."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.connector_packs.jira.signin import KEY as JIRA
from app.connector_packs.jira.signin import url_problem as jira_cloud_url_problem
from app.services.connector_auth.atlassian import request_auth, resolve_credential
from app.services.connector_auth.oidc_client_credentials import OidcTokenError
from app.services.connector_test.auth_result import auth_failure, auth_problem, token_failure
from app.services.connector_test.failure import connection_success
from app.services.connector_test.visible_scopes import (
    CODE_UNAVAILABLE,
    MAX_VISIBLE,
    TIMEOUT_SECONDS,
    ScopeProbeError,
    VisibleScopes,
    check_directly,
    matching_keys,
    missing_from,
    probe_get,
    run_scope_probe,
)
from app.services.jira_connector.api_versions import api_versions, remember_api_version
from app.services.outbound_egress import CONNECTION_JIRA, egress_transport

# One fixed summary per probed endpoint; the account behind the token is never echoed.
SUCCESS_SUMMARIES = {
    "/rest/api/3/myself": "Connected to Jira (REST API 3).",
    "/rest/api/2/myself": "Connected to Jira (REST API 2).",
}
_PROJECT_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")


async def check(config: dict[str, Any], *, httpx_module: Any = httpx) -> dict[str, Any]:
    jira_url = str(config.get("jira_url") or "").strip().rstrip("/")
    problem = auth_problem(JIRA, config)
    if problem:
        return problem
    url_problem = jira_cloud_url_problem(jira_url)
    if url_problem:
        return {"ok": False, "summary": f"Jira: {url_problem}"}
    credential = resolve_credential(JIRA, config)
    if not jira_url or credential is None:
        return {
            "ok": False,
            "summary": "jira_url, jira_auth_mode and the credential of that authentication mode are required.",
        }

    headers = {"Accept": "application/json", **credential.headers()}
    # The API version this instance answered last time first (Data Center has no v3: a 404 every check before).
    endpoints = [f"/rest/api/{version}/myself" for version in api_versions(jira_url)]
    async with httpx_module.AsyncClient(
        timeout=15, follow_redirects=True, transport=egress_transport(CONNECTION_JIRA), auth=request_auth(JIRA, config)
    ) as client:
        for endpoint in endpoints:
            try:
                response = await client.get(f"{jira_url}{endpoint}", headers=headers)
            except OidcTokenError as error:
                return token_failure("Jira", error)
            if response.status_code == 404:
                continue
            if response.status_code >= 400:
                return auth_failure("Jira", JIRA, response.status_code, config)
            remember_api_version(jira_url, endpoint.split("/")[3])
            return connection_success(SUCCESS_SUMMARIES[endpoint])
    return {"ok": False, "summary": "Jira /myself endpoint was not found."}


async def visible_scopes(
    config: dict[str, Any], configured: frozenset[str] | None, *, httpx_module: Any = httpx
) -> VisibleScopes:
    async def probe() -> VisibleScopes:
        base = str(config.get("jira_url") or "").strip().rstrip("/")
        credential = resolve_credential(JIRA, config)
        headers = {"Accept": "application/json", **(credential.headers() if credential else {})}
        async with httpx_module.AsyncClient(
            timeout=TIMEOUT_SECONDS, follow_redirects=True, transport=egress_transport(CONNECTION_JIRA),
            auth=request_auth(JIRA, config),
        ) as client:
            response = await probe_get(client, f"{base}/rest/api/2/project", headers)
            if response.status_code >= 400:
                raise ScopeProbeError(CODE_UNAVAILABLE, response.status_code)
            payload = response.json()
            if not isinstance(payload, list):
                raise ScopeProbeError(CODE_UNAVAILABLE)
            listed = matching_keys((item.get("key") for item in payload if isinstance(item, dict)), _PROJECT_KEY)
            complete = len(listed) <= MAX_VISIBLE
            listed = listed[:MAX_VISIBLE]
            direct = {} if complete else await check_directly(
                client, lambda key: f"{base}/rest/api/2/project/{key}", headers, missing_from(listed, configured))
        return VisibleScopes(tuple(listed), complete, direct)

    return await run_scope_probe(probe)


__all__ = ["check", "visible_scopes"]
