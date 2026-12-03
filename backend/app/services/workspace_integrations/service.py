"""Workspace integrations and their keys, managed by the Workspace's admins and owners."""

from __future__ import annotations

import re
import secrets
import uuid
from datetime import datetime
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import (
    APIKey,
    AuditLog,
    ConnectorWatcher,
    ConnectorWatcherRule,
    OutboundWebhook,
    Project,
    ProjectUserRoleAssignment,
    Task,
    User,
    UserProject,
    UserRole,
    Webhook,
    WorkspaceIntegration,
)
from ...time_utils import ensure_utc, utc_now, utc_now_aware
from ..api_key.route_scopes import route_named_scopes
from ..api_key.service import _hash_api_key, future_expiry, generate_api_key_value, serialize_api_key
from ..project.private_workspace import is_private
from ..secret import encrypt_secret
from ..workspace_authorization import authorize_workspace
from .principal import create_principal, principal_display_name

# What some route accepts, less what an integration never does: administer the platform or manage keys.
INTEGRATION_SCOPES = (route_named_scopes() | {"read", "write"}) - {"admin", "api_keys:read", "api_keys:write"}
NOT_FOUND = {"code": "integration_not_found", "message": "Unknown integration."}
_HOST = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+")


async def _authorize(db: AsyncSession, user: User, workspace_id: str) -> str:
    workspace_id = await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=True)
    if is_private(await db.get(Project, workspace_id)):
        raise HTTPException(status_code=409, detail={
            "state": "denied", "code": "private_workspace",
            "message": "A private Workspace has no integrations; use a shared Workspace."})
    return workspace_id


def _scopes(scopes: list[str] | None) -> list[str]:
    normalized: list[str] = []
    for item in scopes or []:
        scope = str(item or "").strip().lower()
        if scope and scope not in normalized:
            normalized.append(scope)
    refused = [scope for scope in normalized if scope not in INTEGRATION_SCOPES]
    if refused:
        raise HTTPException(status_code=422, detail={
            "code": "scope_not_allowed", "scopes": refused,
            "message": "An integration cannot hold these scopes: " + ", ".join(refused)})
    return normalized


def _name(name: str | None) -> str:
    resolved = str(name or "").strip()
    if not resolved:
        raise HTTPException(status_code=422, detail={"code": "name_required", "message": "A name is required."})
    return resolved[:160]


async def _integration(db: AsyncSession, workspace_id: str, integration_id: str) -> WorkspaceIntegration:
    integration = await db.get(WorkspaceIntegration, integration_id)
    if integration is None or integration.project_id != workspace_id or integration.deleted_at is not None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return integration


async def _keys(db: AsyncSession, integration_id: str) -> list[APIKey]:
    return list((await db.execute(select(APIKey).where(APIKey.integration_id == integration_id)
                                  .order_by(APIKey.created_at.desc()))).scalars().all())


async def _serialize(db: AsyncSession, integration: WorkspaceIntegration) -> dict:
    from .action_grants import granted_actions

    return {
        "id": integration.id,
        "workspace_id": integration.project_id,
        "name": integration.name,
        "scopes": list(integration.scopes or []),
        "callback_hosts": list(integration.callback_hosts or []),
        "has_callback_secret": bool(integration.callback_secret_encrypted),
        "daily_cost_cap_usd": float(integration.daily_cost_cap_usd) if integration.daily_cost_cap_usd is not None
        else None,
        "principal_user_id": integration.principal_user_id,
        "created_by_user_id": integration.created_by_user_id,
        "created_at": ensure_utc(integration.created_at).isoformat() if integration.created_at else None,
        "keys": [serialize_api_key(key) for key in await _keys(db, integration.id)],
        "action_grants": await granted_actions(db, integration),
    }


def _audit(user: User, integration: WorkspaceIntegration, action: str, **details: object) -> AuditLog:
    return AuditLog(user_id=user.id, action=f"workspace_integration.{action}", resource_type="workspace_integration",
                    resource_id=integration.id, project_id=integration.project_id,
                    details={"integration": integration.name, "principal_user_id": integration.principal_user_id,
                             **details})


async def list_integrations(db: AsyncSession, user: User, workspace_id: str) -> list[dict]:
    workspace_id = await _authorize(db, user, workspace_id)
    rows = (await db.execute(select(WorkspaceIntegration).where(
        WorkspaceIntegration.project_id == workspace_id, WorkspaceIntegration.deleted_at.is_(None))
        .order_by(WorkspaceIntegration.name))).scalars().all()
    return [await _serialize(db, row) for row in rows]


async def create_integration(db: AsyncSession, user: User, workspace_id: str, *, name: str,
                             scopes: list[str] | None) -> dict:
    workspace_id = await _authorize(db, user, workspace_id)
    integration_id, resolved_name, resolved_scopes = str(uuid.uuid4()), _name(name), _scopes(scopes)
    principal = await create_principal(db, integration_id=integration_id, workspace_id=workspace_id,
                                       name=resolved_name)
    integration = WorkspaceIntegration(id=integration_id, project_id=workspace_id, name=resolved_name,
                                       scopes=resolved_scopes, principal_user_id=principal.id,
                                       created_by_user_id=user.id)
    db.add(integration)
    await db.flush()
    db.add(_audit(user, integration, "created", scopes=integration.scopes))
    await db.commit()
    return await _serialize(db, integration)


def _hosts(hosts: list[str]) -> list[str]:
    cleaned = sorted({str(host or "").strip().lower() for host in hosts if str(host or "").strip()})
    if any(not _HOST.fullmatch(host) for host in cleaned) or len(cleaned) > 20:
        raise HTTPException(status_code=422, detail={
            "code": "callback_hosts_invalid", "message": "Callback hosts are up to 20 plain host names."})
    return cleaned


def _cap(value: float | None) -> Decimal | None:
    if value is None:
        return None
    if value < 0 or value > 1_000_000:
        raise HTTPException(status_code=422, detail={
            "code": "cost_cap_invalid", "message": "The daily cost cap is between 0 and 1000000 USD."})
    return Decimal(str(value)).quantize(Decimal("0.01"))


async def update_integration(db: AsyncSession, user: User, workspace_id: str, integration_id: str, *,
                             name: str | None, scopes: list[str] | None, callback_hosts: list[str] | None = None,
                             daily_cost_cap_usd: float | None = None, clear_cost_cap: bool = False) -> dict:
    workspace_id = await _authorize(db, user, workspace_id)
    integration = await _integration(db, workspace_id, integration_id)
    if callback_hosts is not None:
        integration.callback_hosts = _hosts(callback_hosts)
    if daily_cost_cap_usd is not None or clear_cost_cap:
        integration.daily_cost_cap_usd = None if clear_cost_cap else _cap(daily_cost_cap_usd)
    if name is not None:
        integration.name = _name(name)
        principal = await db.get(User, integration.principal_user_id)
        if principal is not None:
            principal.display_name = principal_display_name(integration.name)
    if scopes is not None:
        integration.scopes = _scopes(scopes)
        # A key carries the scopes it was issued with; narrowing the integration narrows its keys at once.
        for key in await _keys(db, integration.id):
            key.scopes = list(integration.scopes)
    db.add(_audit(user, integration, "updated", scopes=integration.scopes, callback_hosts=integration.callback_hosts,
                  daily_cost_cap_usd=str(integration.daily_cost_cap_usd)
                  if integration.daily_cost_cap_usd is not None else None))
    await db.commit()
    return await _serialize(db, integration)


async def _stop_what_it_owns(db: AsyncSession, principal_id: str) -> dict[str, int]:
    # Nothing it set up keeps running as it, and it is a member of nothing.
    stopped: dict[str, int] = {}
    for model, owner in ((Task, Task.owner_id), (Webhook, Webhook.owner_id),
                         (OutboundWebhook, OutboundWebhook.created_by), (ConnectorWatcher, ConnectorWatcher.created_by),
                         (ConnectorWatcherRule, ConnectorWatcherRule.created_by)):
        result = await db.execute(update(model).where(owner == principal_id, model.is_active.is_(True))
                                  .values(is_active=False).execution_options(synchronize_session=False))
        stopped[model.__tablename__] = int(result.rowcount or 0)
    await db.execute(delete(ProjectUserRoleAssignment).where(ProjectUserRoleAssignment.user_id == principal_id))
    await db.execute(delete(UserProject).where(UserProject.user_id == principal_id))
    await db.execute(delete(UserRole).where(UserRole.user_id == principal_id))
    return stopped


async def delete_integration(db: AsyncSession, user: User, workspace_id: str, integration_id: str) -> None:
    workspace_id = await _authorize(db, user, workspace_id)
    integration = await _integration(db, workspace_id, integration_id)
    now = utc_now()
    integration.deleted_at = now
    for key in await _keys(db, integration.id):
        key.revoked_at = key.revoked_at or now
    principal = await db.get(User, integration.principal_user_id)
    if principal is not None:
        principal.is_active = False
    stopped = await _stop_what_it_owns(db, integration.principal_user_id)
    db.add(_audit(user, integration, "deleted", stopped=stopped))
    await db.commit()


async def new_callback_secret(db: AsyncSession, user: User, workspace_id: str, integration_id: str) -> dict:
    workspace_id = await _authorize(db, user, workspace_id)
    integration = await _integration(db, workspace_id, integration_id)
    secret = f"ocb_{secrets.token_urlsafe(32)}"
    integration.callback_secret_encrypted = encrypt_secret(secret)
    db.add(_audit(user, integration, "callback_secret_set"))
    await db.commit()
    return {"callback_secret": secret}


async def _issue(db: AsyncSession, integration: WorkspaceIntegration, name: str,
                 expires_at: datetime | None) -> tuple[APIKey, str]:
    raw_key, key_prefix = generate_api_key_value()
    key = APIKey(user_id=integration.principal_user_id, project_id=integration.project_id,
                 integration_id=integration.id, key_hash=_hash_api_key(raw_key), key_prefix=key_prefix,
                 name=name, scopes=list(integration.scopes or []),
                 expires_at=ensure_utc(expires_at) if expires_at else None)
    db.add(key)
    await db.flush()
    return key, raw_key


async def issue_key(db: AsyncSession, user: User, workspace_id: str, integration_id: str, *, name: str,
                    expires_at: datetime | None) -> dict:
    workspace_id = await _authorize(db, user, workspace_id)
    integration = await _integration(db, workspace_id, integration_id)
    key, raw_key = await _issue(db, integration, _name(name), future_expiry(expires_at))
    db.add(_audit(user, integration, "key_issued", key_id=key.id, key_prefix=key.key_prefix))
    await db.commit()
    return {**serialize_api_key(key), "api_key": raw_key}


async def _key(db: AsyncSession, integration: WorkspaceIntegration, key_id: str) -> APIKey:
    key = await db.get(APIKey, key_id)
    if key is None or key.integration_id != integration.id:
        raise HTTPException(status_code=404, detail={"code": "api_key_not_found", "message": "Unknown key."})
    return key


async def rotate_key(db: AsyncSession, user: User, workspace_id: str, integration_id: str, key_id: str) -> dict:
    workspace_id = await _authorize(db, user, workspace_id)
    integration = await _integration(db, workspace_id, integration_id)
    old = await _key(db, integration, key_id)
    if old.revoked_at is not None:
        raise HTTPException(status_code=409, detail={"code": "api_key_revoked", "message": "The key is revoked."})
    old.revoked_at = utc_now()
    # An expiry that has passed is dropped, not carried: the new key would be dead at birth.
    still_valid = old.expires_at if old.expires_at and ensure_utc(old.expires_at) > utc_now_aware() else None
    key, raw_key = await _issue(db, integration, old.name, still_valid)
    db.add(_audit(user, integration, "key_rotated", key_id=key.id, replaced_key_id=old.id,
                  key_prefix=key.key_prefix))
    await db.commit()
    return {**serialize_api_key(key), "api_key": raw_key}


async def revoke_key(db: AsyncSession, user: User, workspace_id: str, integration_id: str, key_id: str) -> dict:
    workspace_id = await _authorize(db, user, workspace_id)
    integration = await _integration(db, workspace_id, integration_id)
    key = await _key(db, integration, key_id)
    if key.revoked_at is None:
        key.revoked_at = utc_now()
        db.add(_audit(user, integration, "key_revoked", key_id=key.id, key_prefix=key.key_prefix))
        await db.commit()
    return serialize_api_key(key)


__all__ = [
    "INTEGRATION_SCOPES", "create_integration", "delete_integration", "issue_key", "list_integrations",
    "new_callback_secret", "revoke_key", "rotate_key", "update_integration",
]
