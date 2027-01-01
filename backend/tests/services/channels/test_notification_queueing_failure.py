"""A delivery the database refuses costs only the queueing: the caller's transaction still commits or rolls back."""

from __future__ import annotations

import logging
import uuid

import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditLog,
    Notification,
    NotificationDeliveryLog,
    NotificationPreference,
    NotificationSubscription,
    Project,
)
from app.services.notification_outbox import create_notification, queue_best_effort
from app.services.team_notification import notify_admins

EVENT = "problem.raised"
TARGET = "private-target@example.test"
MISSING_CHANNEL = 987654
ACTION = "test.caller_work"

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]


async def _subscribe(db, *, created_by: str, channel_config_id: int | None, **scope) -> None:
    # Only a connection without foreign keys can store the reference to a channel that is gone.
    await db.commit()
    async with db.bind.connect() as connection:
        await connection.execute(text("PRAGMA foreign_keys=OFF"))
        await connection.commit()
        await connection.execute(insert(NotificationSubscription).values(
            id=str(uuid.uuid4()), created_by=created_by, event_type=EVENT, channel_type="email", target=TARGET,
            is_active=True, channel_config_id=channel_config_id, **scope))
        await connection.commit()
        await connection.execute(text("PRAGMA foreign_keys=ON"))
        await connection.commit()


async def _committed(db, model, *where) -> int:
    async with AsyncSession(db.bind) as other:
        return (await other.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def _notify(db, path: str, user_id: str, project_id: str) -> None:
    if path == "outbound":
        assert await create_notification(db, user_id=user_id, notification_type=EVENT, title="Private title")
    else:
        await notify_admins(db, notification_type=EVENT, title="Private title", project_id=project_id)


@pytest.mark.parametrize("ending", ["commit", "rollback"])
@pytest.mark.parametrize("path", ["outbound", "project"])
async def test_a_refused_delivery_leaves_the_callers_transaction_usable(db, auth_user, caplog, path, ending):
    user_id = auth_user.id
    project_id = (await db.execute(select(Project.id).limit(1))).scalar_one()
    scope = {"user_id": user_id} if path == "outbound" else {"project_id": project_id}
    await _subscribe(db, created_by=user_id, channel_config_id=MISSING_CHANNEL, **scope)
    db.add(AuditLog(user_id=user_id, action=ACTION, resource_type="test", resource_id="before"))

    with caplog.at_level(logging.WARNING):
        await _notify(db, path, user_id, project_id)

    db.add(AuditLog(user_id=user_id, action=ACTION, resource_type="test", resource_id="after"))
    await db.flush()
    assert await _committed(db, AuditLog, AuditLog.action == ACTION) == 0
    await (db.commit() if ending == "commit" else db.rollback())

    kept = ending == "commit"
    assert await _committed(db, AuditLog, AuditLog.action == ACTION) == (2 if kept else 0)
    assert await _committed(db, Notification, Notification.user_id == user_id,
                            Notification.type == EVENT) == int(kept)
    assert await _committed(db, NotificationDeliveryLog) == 0
    [record] = [record for record in caplog.records if "notification_queueing_failed" in record.getMessage()]
    assert "error_type=IntegrityError" in record.getMessage() and record.exc_info is None
    assert not any(value in caplog.text for value in (TARGET, "Private title", str(MISSING_CHANNEL)))


async def test_a_queued_delivery_is_not_committed_before_the_caller_commits(db, auth_user):
    user_id = auth_user.id
    await _subscribe(db, created_by=user_id, channel_config_id=None, user_id=user_id)
    preference = await db.get(NotificationPreference, user_id) or NotificationPreference(user_id=user_id)
    preference.in_app_enabled = False
    db.add(preference)
    await db.commit()

    # With the in-app notification switched off the savepoint is the first statement that writes.
    await create_notification(db, user_id=user_id, notification_type=EVENT, title="Loops")
    assert (await db.execute(select(func.count()).select_from(NotificationDeliveryLog))).scalar_one() == 1
    assert await _committed(db, NotificationDeliveryLog) == 0
    await db.rollback()

    assert await _committed(db, NotificationDeliveryLog) == 0


async def test_the_callers_own_refused_row_is_raised_to_the_caller(db):
    called = []

    async def queue(_db) -> None:
        called.append(True)

    db.add(Notification(id=str(uuid.uuid4()), user_id=str(uuid.uuid4()), type=EVENT, title="No such person"))
    with pytest.raises(IntegrityError):
        await queue_best_effort(db, queue)

    assert called == []
