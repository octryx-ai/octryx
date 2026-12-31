"""The audit event of a configuration change: secret-safe, attributed, and bound to its Workspace."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import AuditLog, Project, User
from app.services.admin.governance import admin_config_audit_service
from app.services.audit_trail import config_changes


async def _events(db, resource_id: str) -> list[AuditLog]:
    await db.flush()
    return list((await db.execute(select(AuditLog).where(AuditLog.resource_id == resource_id))).scalars())


def _record(db, *, actor: str | None, resource_id: str, project_id: str | None) -> None:
    config_changes.record_admin_config_audit(
        db, actor_user_id=actor, action="connector.update", resource_type="connector", resource_id=resource_id,
        before={"enabled": False, "api_key": "old"}, after={"enabled": True, "api_key": "new"},
        project_id=project_id, details={"client_secret": "hidden", "reason": "rotation"},
    )


@pytest.mark.asyncio
async def test_a_change_is_stored_redacted_with_actor_and_workspace(db):
    actor = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    project = (await db.execute(select(Project).limit(1))).scalar_one()
    resource_id = str(uuid.uuid4())

    _record(db, actor=actor.id, resource_id=resource_id, project_id=project.id)

    [event] = await _events(db, resource_id)
    assert (event.user_id, event.project_id, event.action) == (actor.id, project.id, "connector.update")
    assert event.details == {
        "changed_keys": ["enabled"],
        "before": {"enabled": False, "api_key": "[redacted]"},
        "after": {"enabled": True, "api_key": "[redacted]"},
        "client_secret": "[redacted]",
        "reason": "rotation",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("actor", [None, ""])
async def test_a_change_without_an_actor_is_not_recorded(db, actor):
    resource_id = str(uuid.uuid4())
    _record(db, actor=actor, resource_id=resource_id, project_id=None)
    assert await _events(db, resource_id) == []


def test_the_admin_service_serves_the_same_contract():
    assert set(admin_config_audit_service.__all__) == set(config_changes.__all__)
    for name in config_changes.__all__:
        assert getattr(admin_config_audit_service, name) is getattr(config_changes, name)
