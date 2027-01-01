from __future__ import annotations

from typing import Any

from app.services.connector_auth.atlassian_modes import BITBUCKET
from app.services.outbound_egress import CONNECTION_BITBUCKET, CONNECTION_GITHUB, egress_transport

from ..connector_auth.atlassian import request_auth, resolve_credential
from ..connector_auth.oidc_client_credentials import OidcTokenError
from ..github_url import normalize_github_api_base_url
from .auth_result import auth_failure, auth_problem, token_failure
from .failure import connection_success, http_status_failure


async def _test_bitbucket_cloud(config: dict[str, Any], *, httpx_module: Any) -> dict[str, Any]:
    email = str(config.get("bitbucket_username") or "").strip()
    token = str(config.get("bitbucket_token") or "").strip()
    if not email or not token:
        return {"ok": False, "summary": "Bitbucket Cloud needs the Atlassian account email and an API token."}
    async with httpx_module.AsyncClient(
        timeout=15, follow_redirects=False, transport=egress_transport(CONNECTION_BITBUCKET)
    ) as client:
        response = await client.get("https://api.bitbucket.org/2.0/user", headers={"Accept": "application/json"},
                                    auth=(email, token))
    if response.status_code == 401:
        return {"ok": False, "summary": "Bitbucket Cloud refused the sign-in: check the account email and that the "
                                        "API token was created with Bitbucket scopes."}
    if response.status_code >= 400:
        return http_status_failure("Bitbucket Cloud", response.status_code)
    return connection_success("Connected to Bitbucket Cloud.")


async def test_bitbucket_connection(config: dict[str, Any], *, httpx_module: Any) -> dict[str, Any]:
    problem = auth_problem(BITBUCKET, config)
    if problem:
        return problem
    if str(config.get("bitbucket_deployment") or "").strip().lower() == "cloud":
        return await _test_bitbucket_cloud(config, httpx_module=httpx_module)
    bitbucket_url = str(config.get("bitbucket_url") or "").strip().rstrip("/")
    credential = resolve_credential(BITBUCKET, config)
    if not bitbucket_url or credential is None:
        return {
            "ok": False,
            "summary": "bitbucket_url, bitbucket_auth_mode and the credential of that authentication mode are "
            "required.",
        }

    async with httpx_module.AsyncClient(
        timeout=15, follow_redirects=True, transport=egress_transport(CONNECTION_BITBUCKET),
        auth=request_auth(BITBUCKET, config),
    ) as client:
        try:
            response = await client.get(
                f"{bitbucket_url}/rest/api/1.0/application-properties",
                headers={"Accept": "application/json", **credential.headers()},
            )
        except OidcTokenError as error:
            return token_failure("Bitbucket", error)
    if response.status_code >= 400:
        return auth_failure("Bitbucket", BITBUCKET, response.status_code, config)
    payload = response.json()
    return connection_success("Connected to Bitbucket.", version=payload.get("version"))


async def test_github_connection(config: dict[str, Any], *, httpx_module: Any) -> dict[str, Any]:
    github_url = normalize_github_api_base_url(config.get("github_url"))
    github_token = str(config.get("github_token") or "").strip()
    if not github_url or not github_token:
        return {
            "ok": False,
            "summary": "github_url and github_token are required.",
        }

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {github_token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    async with httpx_module.AsyncClient(
        timeout=15, follow_redirects=True, transport=egress_transport(CONNECTION_GITHUB)
    ) as client:
        response = await client.get(f"{github_url}/user", headers=headers)
    if response.status_code >= 400:
        return http_status_failure("GitHub", response.status_code)
    return connection_success("Connected to GitHub.")
