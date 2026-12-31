"""Who may sign in with a password: the "Sign in only through SSO" setting and the auth:login permission."""

from __future__ import annotations

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ..config_store.values import get_system_config_value
from ..security_permissions import user_has_permission
from ..system_config.constants import AGENT_AUTH_LOGIN_MODE_KEY
from .audit import record_auth_audit_event

PASSWORD_LOGIN_DISABLED_DETAIL = "Password login is disabled. Please use SSO."
LOGIN_NOT_PERMITTED_DETAIL = "Login is not permitted for this user"

_ENABLED_VALUES = frozenset({"1", "true", "yes", "on"})


async def password_login_disabled(db: AsyncSession) -> bool:
    raw = await get_system_config_value(db, AGENT_AUTH_LOGIN_MODE_KEY)
    return str(raw or "").strip().lower() in _ENABLED_VALUES


async def login_permitted(db: AsyncSession, user_id: str) -> bool:
    return await user_has_permission(db, user_id, resource="auth", action="login")


async def record_password_login_refused(
    db: AsyncSession, *, username: str, method: str, request: Request | None
) -> None:
    user_id = (await db.execute(select(User.id).where(User.username == username))).scalar_one_or_none()
    record_auth_audit_event(
        db,
        user_id=user_id,
        action="auth.login.blocked",
        details={"reason": "password_login_disabled", "method": method, "username": username},
        request=request,
    )
    await db.commit()


__all__ = [
    "LOGIN_NOT_PERMITTED_DETAIL",
    "PASSWORD_LOGIN_DISABLED_DETAIL",
    "login_permitted",
    "password_login_disabled",
    "record_password_login_refused",
]
