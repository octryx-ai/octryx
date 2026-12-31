"""Routes take their access requirements from one public module, and each requirement still refuses."""

from __future__ import annotations

import importlib
import uuid

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.models import User
from app.services.auth.tokens import create_access_token, hash_password
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

BOUNDARY = "app.web.route_security"
CONSUMER_ROOTS = ("app/web/", "app/api/routes/identity/", "app/http_setup.py")


@pytest.fixture
def route_security():
    return importlib.import_module(BOUNDARY)


@pytest.fixture
async def member(db) -> User:
    suffix = uuid.uuid4().hex[:8]
    user = User(username=f"member-{suffix}", email=f"member-{suffix}@example.com",
                password_hash=hash_password("gate-Test-Pw-123"), is_active=True)
    db.add(user)
    await db.flush()
    return user


def _request(**headers: str) -> Request:
    raw = [(name.replace("_", "-").encode(), value.encode()) for name, value in headers.items()]
    return Request({"type": "http", "method": "POST", "scheme": "http", "path": "/", "query_string": b"",
                    "server": ("testserver", 80), "headers": [(b"host", b"testserver"), *raw]})


def _signed_in(user: User) -> Request:
    return _request(authorization=f"Bearer {create_access_token(user.id)}")


def test_consumers_use_the_public_boundary_and_route_gates_do_not_import_it_back():
    sources = {path: text for path, text in app_sources().items() if path.startswith(CONSUMER_ROOTS)}
    graph, private = python_edges(index_sources(sources))
    assert [item for item in sorted(private) if "api_guards" in item or f"-> {BOUNDARY}" in item] == []
    assert {"app.web.routers", "app.api.routes"} <= {source for source, targets in graph.items() if BOUNDARY in targets}
    assert BOUNDARY not in graph["app.web.route_gates"]


async def test_an_anonymous_caller_is_refused_by_every_requirement(db, route_security):
    for refused in (
        route_security.require_active_api_principal(_request(), db),
        route_security.require_admin_api(_request(), db),
        route_security.require_admin_permission_api(_request(), db, resource="users", action="read"),
    ):
        with pytest.raises(HTTPException) as error:
            await refused
        assert error.value.status_code == 401


async def test_a_member_is_a_principal_but_neither_admin_nor_permission_holder(db, member, route_security):
    assert (await route_security.require_active_api_principal(_signed_in(member), db)).id == member.id
    with pytest.raises(HTTPException) as admin:
        await route_security.require_admin_api(_signed_in(member), db)
    assert (admin.value.status_code, admin.value.detail) == (403, "Admin role required")
    with pytest.raises(HTTPException) as permission:
        await route_security.require_admin_permission_api(_signed_in(member), db, resource="users", action="write")
    assert (permission.value.status_code, permission.value.detail) == (403, "Permission required: users:write")


async def test_an_inactive_account_is_refused(db, member, route_security):
    member.is_active = False
    await db.flush()
    with pytest.raises(HTTPException) as error:
        await route_security.require_active_api_principal(_signed_in(member), db)
    assert error.value.status_code == 401


async def test_an_artifact_outside_every_allowed_root_is_refused(db, member, route_security, tmp_path):
    with pytest.raises(HTTPException) as error:
        await route_security.resolve_user_artifact_context(db, member, str(tmp_path / "secret.txt"))
    assert (error.value.status_code, error.value.detail) == (403, "Artifact path must stay inside an allowed workspace")


def test_only_cookie_authentication_needs_the_same_origin(route_security):
    foreign = {"cookie": "access_token=value", "origin": "https://foreign.example"}
    with pytest.raises(HTTPException) as error:
        route_security.enforce_same_origin_for_cookie_auth(_request(**foreign))
    assert error.value.status_code == 403
    route_security.enforce_same_origin_for_cookie_auth(_request(**foreign, authorization="Bearer value"))
    route_security.enforce_same_origin_for_cookie_auth(_request(origin="https://foreign.example"))
