"""The browser password login asks for the same auth:login permission as the API login."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.http_security import ACCESS_TOKEN_COOKIE
from app.models import AuditLog, Permission, RefreshToken, Role, User, UserRole
from app.services.auth import hash_password

PASSWORD = "Browser-Login-Pw-1"
LOGIN_PATHS = ("/chat/login", "/admin/login")

pytestmark = pytest.mark.asyncio


async def _user(db, *role_names: str) -> User:
    user = User(
        username="browser-login",
        email="browser-login@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="Browser Login",
        is_active=True,
    )
    db.add(user)
    await db.flush()
    for name in role_names:
        role = (await db.execute(select(Role).where(Role.name == name))).scalar_one()
        db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.commit()
    return user


async def _custom_role(db, *permissions: tuple[str, str]) -> str:
    role = Role(name="custom-role", description="Custom role")
    db.add(role)
    await db.flush()
    db.add_all(Permission(role_id=role.id, resource=resource, action=action) for resource, action in permissions)
    await db.commit()
    return role.name


async def _sign_in(client, path: str, password: str = PASSWORD):
    return await client.post(
        path, data={"username": "browser-login", "password": password}, follow_redirects=False
    )


async def _assert_refused_without_session(client, db, path: str, user: User) -> None:
    response = await _sign_in(client, path)

    assert response.status_code == 403
    assert "Login is not permitted for this user" in response.text
    assert "set-cookie" not in response.headers
    assert client.cookies.get(ACCESS_TOKEN_COOKIE) is None
    assert (await client.get("/api/v1/auth/whoami")).status_code == 401
    tokens = (await db.execute(select(RefreshToken).where(RefreshToken.user_id == user.id))).scalars().all()
    assert tokens == []
    events = (
        await db.execute(
            select(AuditLog).where(AuditLog.user_id == user.id, AuditLog.action.like("auth.login.%"))
        )
    ).scalars().all()
    assert [event.action for event in events] == ["auth.login.blocked"]
    assert events[0].details == {
        "reason": "missing_auth_login_permission", "method": "password_web", "username": user.username,
    }


@pytest.mark.parametrize("path", LOGIN_PATHS)
@pytest.mark.parametrize("roles", [(), ("technical",)], ids=["no-role", "technical"])
async def test_an_account_without_the_login_permission_gets_no_browser_session(client, db, path, roles):
    user = await _user(db, *roles)
    await _assert_refused_without_session(client, db, path, user)


@pytest.mark.parametrize("path", LOGIN_PATHS)
async def test_a_custom_role_without_the_login_permission_is_refused(client, db, path):
    user = await _user(db, await _custom_role(db, ("projects", "read")))
    await _assert_refused_without_session(client, db, path, user)


@pytest.mark.parametrize("path", LOGIN_PATHS)
@pytest.mark.parametrize("role", ["admin", "operator", "viewer"])
async def test_the_default_human_roles_still_sign_in(client, db, path, role):
    await _user(db, role)

    response = await _sign_in(client, path)

    assert response.status_code == 303, response.text
    assert response.headers["location"] == "/chat"
    assert client.cookies.get(ACCESS_TOKEN_COOKIE)


@pytest.mark.parametrize("path", LOGIN_PATHS)
async def test_a_custom_role_with_the_login_permission_signs_in(client, db, path):
    await _user(db, await _custom_role(db, ("auth", "login")))

    assert (await _sign_in(client, path)).status_code == 303


async def test_a_wrong_password_does_not_reveal_the_missing_permission(client, db):
    await _user(db)

    response = await _sign_in(client, "/chat/login", password="wrong")

    assert response.status_code == 401
    assert "Invalid credentials" in response.text
    assert "not permitted" not in response.text
