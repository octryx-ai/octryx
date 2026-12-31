from __future__ import annotations

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import select

from app.main import app
from app.models import User
from app.services.api_key.key_scopes import key_grants
from app.services.api_key.route_scopes import ANY_KEY, PREFIX_SCOPES, _segments, required_scope
from app.services.auth.service import get_current_user
from app.web.route_gates.route_principal import depends_on
from tests.services.auth.api_key_support import filled, key_headers, key_routes, request_unlimited, websocket_routes


def test_every_route_that_accepts_a_key_names_the_scope_it_needs():
    unclassified = sorted(f"{method} {route.path}" for route in key_routes(app) for method in route.methods
                          if required_scope(method, route.path) is None)
    assert unclassified == []


def test_every_prefix_of_the_table_names_a_route():
    paths = [_segments(route.path) for route in app.routes if isinstance(route, APIRoute)]
    stale = sorted(prefix for prefix in PREFIX_SCOPES
                   if not any(path[: len(_segments(prefix))] == _segments(prefix) for path in paths))
    assert stale == []


def test_no_websocket_takes_an_api_key():
    assert [route.path for route in websocket_routes(app) if depends_on(route, get_current_user)] == []


@pytest.mark.parametrize(("scopes", "required", "granted"), [
    (["sessions:read"], "sessions:read", True),
    (["sessions:read"], "sessions:write", False),
    (["read"], "workflow:read", True),
    (["read"], "workflow:execute", False),
    (["write"], "workflow:execute", True),
    (["write"], "admin", False),
    (["admin"], "tasks:trigger", True),
    ([], ANY_KEY, True),
    (["admin"], "no_key", False),
    (["read"], "api_keys:read", False),
    (["write"], "api_keys:write", False),
])
def test_broad_scopes_cover_their_kind(scopes, required, granted):
    assert key_grants(scopes, required) is granted


@pytest.mark.asyncio
async def test_a_key_without_the_scope_is_refused_on_every_classified_route(client, db):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    headers = await key_headers(db, admin.id, [])
    wrong = []
    for route in key_routes(app):
        for method in sorted(route.methods - {"HEAD"}):
            if required_scope(method, route.path) == ANY_KEY:
                continue
            response = await request_unlimited(client, method, filled(route.path), headers=headers)
            detail = response.json().get("detail") if response.headers.get("content-type", "").startswith(
                "application/json") else None
            if response.status_code != 403 or not isinstance(detail, dict) or detail.get("code") != "scope_missing":
                wrong.append((method, route.path, response.status_code))
    assert wrong == []


@pytest.mark.asyncio
async def test_a_personal_key_keeps_working_within_its_scopes(client, db):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    headers = await key_headers(db, admin.id, ["sessions:read"])
    assert (await client.get("/api/v1/sessions", headers=headers)).status_code == 200
    assert (await client.get("/api/v1/auth/whoami", headers=headers)).status_code == 200
    refused = await client.post("/api/v1/sessions", json={}, headers=headers)
    assert refused.status_code == 403
    assert refused.json()["detail"] == {"state": "denied", "code": "scope_missing", "required_scope": "sessions:write",
                                        "message": "The API key lacks the scope sessions:write."}
    assert (await client.get("/api/v1/projects", headers=headers)).status_code == 403


@pytest.mark.asyncio
async def test_a_key_never_manages_keys(client, db):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    headers = await key_headers(db, admin.id, ["admin"])
    response = await client.post("/api/v1/api-keys", json={"name": "minted", "scopes": ["admin"]}, headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "scope_missing"


def test_a_read_only_rule_never_admits_a_write_method():
    assert required_scope("POST", "/api/v1/reports/export") == "write"
    assert required_scope("POST", "/api/v1/feature-flags/{key}") == "no_key"
    assert required_scope("GET", "/api/v1/feature-flags/{key}") == ANY_KEY


def test_only_the_exact_change_impact_query_is_a_read_post():
    from app.services.api_key.route_scopes import required_scope

    path = "/api/v1/workspaces/{workspace_id}/repositories/code-graph/change-impact"
    assert required_scope("POST", path) == "source_control:read"
    assert required_scope("DELETE", path) == "source_control:write"
    assert required_scope("POST", path + "/other") == "source_control:write"
