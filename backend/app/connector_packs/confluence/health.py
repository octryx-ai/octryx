"""Confluence probes: the connection test and the spaces the account can see."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.connector_packs.confluence.signin import KEY as CONFLUENCE
from app.connector_packs.confluence.signin import url_problem as confluence_cloud_url_problem
from app.services.connector_auth.atlassian import request_auth, resolve_credential
from app.services.connector_auth.oidc_client_credentials import OidcTokenError
from app.services.connector_test.auth_result import auth_failure, auth_problem, token_failure
from app.services.connector_test.failure import connection_success
from app.services.connector_test.visible_scopes import (
    CODE_UNAVAILABLE,
    MAX_PAGES,
    PAGE_SIZE,
    TIMEOUT_SECONDS,
    ScopeProbeError,
    VisibleScopes,
    check_directly,
    matching_keys,
    missing_from,
    probe_get,
    run_scope_probe,
)
from app.services.outbound_egress import CONNECTION_CONFLUENCE, egress_transport

_SPACE_KEY = re.compile(r"^~?[A-Za-z0-9_]{1,64}$")


async def check(config: dict[str, Any], *, httpx_module: Any = httpx) -> dict[str, Any]:
    confluence_url = str(config.get("confluence_url") or "").strip().rstrip("/")
    problem = auth_problem(CONFLUENCE, config)
    if problem:
        return problem
    credential = resolve_credential(CONFLUENCE, config)
    if not confluence_url or credential is None:
        return {
            "ok": False,
            "summary": "confluence_url, confluence_auth_mode and the credential of that authentication mode are "
            "required.",
        }
    cloud_url_problem = confluence_cloud_url_problem(confluence_url)
    if cloud_url_problem:
        # Refused, never rewritten: the admin sets the /wiki URL explicitly.
        return {"ok": False, "summary": cloud_url_problem}

    async with httpx_module.AsyncClient(
        timeout=15,
        follow_redirects=True,
        transport=egress_transport(CONNECTION_CONFLUENCE),
        auth=request_auth(CONFLUENCE, config),
    ) as client:
        try:
            response = await client.get(
                f"{confluence_url}/rest/api/space",
                headers={"Accept": "application/json", **credential.headers()},
                params={"limit": 1},
            )
        except OidcTokenError as error:
            return token_failure("Confluence", error)
    if response.status_code >= 400:
        return auth_failure("Confluence", CONFLUENCE, response.status_code, config)
    payload = response.json()
    return connection_success("Connected to Confluence.", counts={"visible_spaces_in_sample": payload.get("size")})


async def visible_scopes(
    config: dict[str, Any], configured: frozenset[str] | None, *, httpx_module: Any = httpx
) -> VisibleScopes:
    async def probe() -> VisibleScopes:
        base = str(config.get("confluence_url") or "").strip().rstrip("/")
        credential = resolve_credential(CONFLUENCE, config)
        headers = {"Accept": "application/json", **(credential.headers() if credential else {})}
        listed: list[str] = []
        complete = False
        async with httpx_module.AsyncClient(
            timeout=TIMEOUT_SECONDS, follow_redirects=True, transport=egress_transport(CONNECTION_CONFLUENCE),
            auth=request_auth(CONFLUENCE, config),
        ) as client:
            for page in range(MAX_PAGES):
                response = await probe_get(client, f"{base}/rest/api/space", headers,
                                           {"start": page * PAGE_SIZE, "limit": PAGE_SIZE})
                if response.status_code >= 400:
                    raise ScopeProbeError(CODE_UNAVAILABLE, response.status_code)
                payload = response.json()
                results = payload.get("results") if isinstance(payload, dict) else None
                if not isinstance(results, list):
                    raise ScopeProbeError(CODE_UNAVAILABLE)
                listed += matching_keys((item.get("key") for item in results if isinstance(item, dict)), _SPACE_KEY)
                if len(results) < PAGE_SIZE or not (payload.get("_links") or {}).get("next"):
                    complete = True
                    break
            direct = {} if complete else await check_directly(
                client, lambda key: f"{base}/rest/api/space/{key}", headers, missing_from(listed, configured))
        return VisibleScopes(tuple(listed), complete, direct)

    return await run_scope_probe(probe)


__all__ = ["check", "visible_scopes"]
