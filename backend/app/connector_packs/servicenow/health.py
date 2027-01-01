"""ServiceNow probes: the Table API or each configured Scripted REST endpoint, and the readable tables."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.services.connector_auth.atlassian_modes import AtlassianAuthConfigError
from app.services.connector_auth.oidc_client_credentials import OidcTokenError
from app.services.connector_auth.servicenow import resolve_servicenow_auth, validate_servicenow_auth_config
from app.services.connector_test.auth_result import token_failure
from app.services.connector_test.failure import connection_success, http_status_failure
from app.services.connector_test.visible_scopes import (
    TIMEOUT_SECONDS,
    VisibleScopes,
    check_directly,
    run_scope_probe,
)
from app.services.outbound_egress import CONNECTION_SERVICENOW, egress_transport
from app.services.servicenow_scripted import ScriptedEndpointError, scripted_api
from app.services.servicenow_scripted_fetch import fetch_records

_TABLE = re.compile(r"^[A-Za-z0-9_]{1,80}$")


async def check(config: dict[str, Any], *, httpx_module: Any = httpx) -> dict[str, Any]:
    base_url = str(config.get("servicenow_url") or "").strip().rstrip("/")
    try:
        validate_servicenow_auth_config(config)
        api = scripted_api(config)
    except (AtlassianAuthConfigError, ScriptedEndpointError) as error:
        return {"ok": False, "summary": str(error)}
    credential = resolve_servicenow_auth(config)
    if not base_url or credential is None:
        return {"ok": False, "summary": "servicenow_url and the credential of the authentication mode are required."}
    headers = {"Accept": "application/json", **credential.headers()}
    async with httpx_module.AsyncClient(
        timeout=15, follow_redirects=False, transport=egress_transport(CONNECTION_SERVICENOW),
        auth=credential.http_auth(),
    ) as client:
        if api is None:
            try:
                response = await client.get(
                    f"{base_url}/api/now/table/incident", params={"sysparm_limit": 1}, headers=headers
                )
            except OidcTokenError as error:
                return token_failure("ServiceNow", error)
            if response.status_code >= 400:
                return http_status_failure("ServiceNow", response.status_code)
            return connection_success("Connected to ServiceNow (Table API).")
        endpoints: dict[str, dict[str, Any]] = {}
        for table, path in api.paths.items():
            try:
                _records, total = await fetch_records(
                    client, base_url, path, table, limit=1, page_size=1, headers=headers
                )
            except OidcTokenError as error:
                return token_failure("ServiceNow", error)
            except ScriptedEndpointError as error:
                endpoints[table] = {"ok": False, "code": error.code, "http_status": error.http_status}
            else:
                endpoints[table] = {"ok": True, "total": total}
    ok = all(endpoint["ok"] for endpoint in endpoints.values())
    summary = "; ".join(
        f"{table}: {'OK, total ' + str(result['total']) if result['ok'] else result['code']}"
        for table, result in endpoints.items()
    )
    return {"ok": ok, "summary": f"ServiceNow Scripted REST: {summary}.", "endpoints": endpoints}


async def visible_scopes(
    config: dict[str, Any], configured: frozenset[str] | None, *, httpx_module: Any = httpx
) -> VisibleScopes | None:
    try:
        if scripted_api(config) is not None:
            return None  # Scripted REST: the connection test reports each endpoint already
    except ScriptedEndpointError:
        return None
    tables = sorted(key for key in configured or () if _TABLE.fullmatch(key))
    if not tables:
        return None  # no configured table: nothing to compare, and no cheap listing of tables exists

    async def probe() -> VisibleScopes:
        base = str(config.get("servicenow_url") or "").strip().rstrip("/")
        credential = resolve_servicenow_auth(config)
        headers = {"Accept": "application/json", **(credential.headers() if credential else {})}
        async with httpx_module.AsyncClient(
            timeout=TIMEOUT_SECONDS, follow_redirects=False, transport=egress_transport(CONNECTION_SERVICENOW),
            auth=credential.http_auth() if credential else None,
        ) as client:
            direct = await check_directly(
                client, lambda table: f"{base}/api/now/table/{table}?sysparm_limit=1", headers, tables)
        return VisibleScopes(tuple(key for key, seen in direct.items() if seen), True, direct)

    return await run_scope_probe(probe)


__all__ = ["check", "visible_scopes"]
