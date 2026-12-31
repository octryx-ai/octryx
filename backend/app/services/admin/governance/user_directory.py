"""The user directory: every user with roles and groups, and a user's linked OIDC identities without credentials."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import IdentityProvider, User, UserIdentity
from ._admin_user_queries import _list_groups, _list_role_names, serialize_user

__all__ = ["list_user_oidc_identities", "list_users"]

SENSITIVE_CLAIM_KEY_PARTS = ("access_token", "id_token", "refresh_token", "secret", "password", "assertion", "cookie")


async def list_users(db: AsyncSession) -> list[dict[str, Any]]:
    result = await db.execute(select(User).order_by(User.created_at))
    users = result.scalars().all()
    payloads: list[dict[str, Any]] = []
    for user in users:
        payloads.append(serialize_user(user, await _list_role_names(db, user.id), await _list_groups(db, user.id)))
    return payloads


def _sanitize_oidc_claims(value: Any) -> Any:
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            normalized_key = str(key or "").strip().lower()
            if any(part in normalized_key for part in SENSITIVE_CLAIM_KEY_PARTS):
                sanitized[str(key)] = "[redacted]"
            else:
                sanitized[str(key)] = _sanitize_oidc_claims(item)
        return sanitized
    if isinstance(value, list):
        return [_sanitize_oidc_claims(item) for item in value]
    return value


async def list_user_oidc_identities(db: AsyncSession, *, user_id: str) -> list[dict[str, Any]]:
    user = (await db.execute(select(User.id).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    rows = (
        await db.execute(
            select(UserIdentity, IdentityProvider)
            .join(IdentityProvider, IdentityProvider.id == UserIdentity.provider_id)
            .where(UserIdentity.user_id == user_id)
            .order_by(UserIdentity.last_login_at.desc(), UserIdentity.created_at.desc())
        )
    ).all()
    payload: list[dict[str, Any]] = []
    for identity, provider in rows:
        profile = identity.profile_json if isinstance(identity.profile_json, dict) else {}
        payload.append(
            {
                "id": identity.id,
                "provider_id": provider.id,
                "provider_name": provider.name or "",
                "provider_type": provider.provider_type or "",
                "subject": identity.subject or "",
                "external_email": identity.external_email or "",
                "external_username": identity.external_username or "",
                "external_groups": list(identity.external_groups_json or []),
                "profile": _sanitize_oidc_claims(profile),
                "last_login_at": identity.last_login_at.isoformat() if identity.last_login_at else None,
                "created_at": identity.created_at.isoformat() if identity.created_at else None,
                "updated_at": identity.updated_at.isoformat() if identity.updated_at else None,
            }
        )
    return payload
