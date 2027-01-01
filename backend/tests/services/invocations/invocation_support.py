from __future__ import annotations

from app.services.workspace_integrations.invocations import starts
from app.services.workspace_integrations.invocations.starts import Started


async def integration_key(client, auth_headers, workspace_id: str, scopes: list[str]) -> tuple[dict, dict]:
    base = f"/api/v1/workspaces/{workspace_id}/integrations"
    created = await client.post(base, json={"name": "Order portal", "scopes": scopes}, headers=auth_headers)
    assert created.status_code == 201, created.text
    integration = created.json()
    key = await client.post(f"{base}/{integration['id']}/keys", json={"name": "production"}, headers=auth_headers)
    assert key.status_code == 201, key.text
    return integration, {"X-API-Key": key.json()["api_key"]}


def scripted_starts(monkeypatch, links: dict, status: str = "queued", calls: list | None = None) -> list:
    calls = [] if calls is None else calls

    async def start(db, user, invocation, **_ports):
        calls.append((invocation.target_kind, invocation.target_key, dict(invocation.input or {})))
        return Started(status, links=dict(links))

    monkeypatch.setattr(starts, "STARTERS", {kind: start for kind in ("workflow", "action", "agent")})
    from app.services.workspace_integrations.invocations import service

    monkeypatch.setattr(service, "STARTERS", starts.STARTERS)
    return calls
