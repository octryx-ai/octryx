"""The least-privilege principal an inbound webhook run executes as. A webhook run never inherits the rights of the
admin who created it."""

from __future__ import annotations

import secrets
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ProjectUserRoleAssignment, Role, User, UserProject, UserRole
from ..models.integration.webhook import Webhook
from ..models.security.service_identity import (
    ACCOUNT_TYPE_WEBHOOK_SERVICE,
    SERVICE_USER_PROJECT_ROLE,
    SERVICE_USER_ROLE,
    has_viewer_binding,
    webhook_service_username,
)

STATE_WEBHOOK_SERVICE_USER_NOT_CONFIGURED = "webhook_service_user_not_configured"
_EMAIL_DOMAIN = "webhook-service.octryx.invalid"


class WebhookServiceUserConflictError(RuntimeError):
    pass


async def ensure_webhook_service_user(db: AsyncSession, webhook: Webhook) -> User:
    from .auth import hash_password

    username = webhook_service_username(webhook.id)
    user = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
    if user is not None and user.account_type != ACCOUNT_TYPE_WEBHOOK_SERVICE:
        raise WebhookServiceUserConflictError(f"username '{username}' belongs to another account")
    if user is None:
        user = User(
            id=str(uuid.uuid4()),
            username=username,
            email=f"{username}@{_EMAIL_DOMAIN}",
            password_hash=hash_password(secrets.token_urlsafe(48)),
            auth_source=ACCOUNT_TYPE_WEBHOOK_SERVICE,
            account_type=ACCOUNT_TYPE_WEBHOOK_SERVICE,
            display_name=f"{webhook.name} (webhook service)"[:200],
            is_active=True,
        )
        db.add(user)
        await db.flush()
    user.is_active = True
    if await has_viewer_binding(db, user.id, webhook.project_id):
        # Idempotent: nothing is deleted and re-inserted when the membership already matches, so concurrent
        # alerts never collide on the membership unique indexes.
        return user
    viewer = (await db.execute(select(Role).where(Role.name == SERVICE_USER_ROLE))).scalar_one_or_none()
    if viewer is None:
        raise RuntimeError(f"The '{SERVICE_USER_ROLE}' role is not seeded")
    await db.execute(delete(UserRole).where(UserRole.user_id == user.id))
    db.add(UserRole(user_id=user.id, role_id=viewer.id))
    await db.execute(delete(ProjectUserRoleAssignment).where(ProjectUserRoleAssignment.user_id == user.id))
    await db.execute(delete(UserProject).where(UserProject.user_id == user.id))
    db.add(UserProject(user_id=user.id, project_id=webhook.project_id, role=SERVICE_USER_PROJECT_ROLE))
    db.add(
        ProjectUserRoleAssignment(user_id=user.id, project_id=webhook.project_id, role_name=SERVICE_USER_PROJECT_ROLE)
    )
    await db.flush()
    return user


__all__ = [
    "ACCOUNT_TYPE_WEBHOOK_SERVICE",
    "STATE_WEBHOOK_SERVICE_USER_NOT_CONFIGURED",
    "WebhookServiceUserConflictError",
    "ensure_webhook_service_user",
    "webhook_service_username",
]
