"""A refresh token renews a sign-in only while its account may still sign in (auth:login)."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, select

from app.models import IdentityProvider, Permission, RefreshToken, Role, User, UserRole
from app.services.auth import create_refresh_token, hash_password

PASSWORD = "Refresh-Login-Pw-1"
REFRESH_PATH = "/api/v1/auth/refresh"

pytestmark = pytest.mark.asyncio


async def _user(db, role_name: str) -> User:
    user = User(
        username="refresh-login",
        email="refresh-login@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="Refresh Login",
        is_active=True,
    )
    db.add(user)
    await db.flush()
    await _grant(db, user.id, role_name)
    return user


async def _grant(db, user_id: str, role_name: str) -> None:
    role = (await db.execute(select(Role).where(Role.name == role_name))).scalar_one()
    db.add(UserRole(user_id=user_id, role_id=role.id))
    await db.commit()


async def _remove_roles(db, user_id: str) -> None:
    await db.execute(delete(UserRole).where(UserRole.user_id == user_id))
    await db.commit()


async def _api_sign_in(client) -> str:
    response = await client.post("/api/v1/auth/login", data={"username": "refresh-login", "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["refresh_token"]


async def _browser_sign_in(client) -> str:
    response = await client.post(
        "/chat/login", data={"username": "refresh-login", "password": PASSWORD}, follow_redirects=False
    )
    assert response.status_code == 303, response.text
    return client.cookies["refresh_token"]


async def _refresh(client, token: str):
    return await client.post(REFRESH_PATH, json={"refresh_token": token})


async def _tokens(db, user_id: str) -> list[RefreshToken]:
    statement = select(RefreshToken).where(RefreshToken.user_id == user_id).execution_options(populate_existing=True)
    return list((await db.execute(statement)).scalars().all())


async def _assert_refused_for_good(client, db, user_id: str, token: str) -> None:
    refused = await _refresh(client, token)

    assert refused.status_code == 401
    assert "access_token" not in refused.json()
    rows = await _tokens(db, user_id)
    assert len(rows) == 1, "a refused refresh issues no replacement"
    assert rows[0].revoked_at is not None

    # Getting the permission back needs a new sign-in; the refused token stays dead.
    await _grant(db, user_id, "viewer")
    assert (await _refresh(client, token)).status_code == 401
    assert len(await _tokens(db, user_id)) == 1


@pytest.mark.parametrize("sign_in", [_api_sign_in, _browser_sign_in], ids=["api", "browser"])
@pytest.mark.parametrize("remaining_role", [None, "technical"])
async def test_losing_the_login_permission_ends_the_refresh_chain(client, db, sign_in, remaining_role):
    user_id = (await _user(db, "viewer")).id
    token = await sign_in(client)
    await _remove_roles(db, user_id)
    if remaining_role:
        await _grant(db, user_id, remaining_role)

    await _assert_refused_for_good(client, db, user_id, token)


async def test_removing_the_permission_from_the_role_ends_the_refresh_chain(client, db):
    role = Role(name="refresh-custom", description="Custom role")
    db.add(role)
    await db.flush()
    db.add(Permission(role_id=role.id, resource="auth", action="login"))
    await db.commit()
    role_id = role.id
    user_id = (await _user(db, "refresh-custom")).id
    token = await _api_sign_in(client)
    await db.execute(delete(Permission).where(Permission.role_id == role_id))
    await db.commit()

    await _assert_refused_for_good(client, db, user_id, token)


async def _sso_token(db, user_id: str) -> tuple[str, str]:
    provider = IdentityProvider(name="refresh-sso", provider_type="oidc", client_id="client", is_active=True)
    db.add(provider)
    await db.flush()
    token = await create_refresh_token(db, user_id=user_id, provider_id=provider.id)
    provider_id = provider.id
    await db.commit()
    return token, provider_id


async def test_an_sso_session_is_refused_after_permission_loss(client, db):
    user_id = (await _user(db, "viewer")).id
    token, _provider_id = await _sso_token(db, user_id)
    await _remove_roles(db, user_id)

    await _assert_refused_for_good(client, db, user_id, token)


async def test_a_permitted_sso_session_keeps_its_provider_when_it_rotates(client, db):
    user_id = (await _user(db, "viewer")).id
    token, provider_id = await _sso_token(db, user_id)

    assert (await _refresh(client, token)).status_code == 200
    assert [row.provider_id for row in await _tokens(db, user_id)] == [provider_id, provider_id]


@pytest.mark.parametrize("sign_in", [_api_sign_in, _browser_sign_in], ids=["api", "browser"])
@pytest.mark.parametrize("role", ["admin", "operator", "viewer"])
async def test_a_permitted_account_keeps_refreshing(client, db, sign_in, role):
    await _user(db, role)
    token = await sign_in(client)

    first = await _refresh(client, token)
    assert first.status_code == 200, first.text
    replacement = first.json()["refresh_token"]
    assert replacement != token
    assert (await _refresh(client, replacement)).status_code == 200
    assert (await _refresh(client, token)).status_code == 401


async def test_a_refusal_leaves_other_accounts_signed_in(client, db):
    user_id = (await _user(db, "viewer")).id
    token = await _api_sign_in(client)
    admin_id = (await db.execute(select(User.id).where(User.username == "admin"))).scalar_one()
    other_token = await create_refresh_token(db, user_id=admin_id)
    await db.commit()
    await _remove_roles(db, user_id)

    assert (await _refresh(client, token)).status_code == 401
    assert (await _refresh(client, other_token)).status_code == 200
