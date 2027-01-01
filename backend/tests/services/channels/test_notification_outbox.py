"""A secret-expiry notice is stored and queued in the caller's transaction, and the unread filter lists the unread."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import Notification, NotificationDeliveryLog, NotificationPreference, NotificationSubscription
from app.services.content_fencing.untrusted import untrusted_section
from app.services.secret import process_secret_expiry_alerts, set_secret_value
from app.services.team_notification import create_notification, list_notifications, mark_notification_read
from app.time_utils import utc_now


async def _subscribe(db, user_id: str, event_type: str) -> str:
    subscription = NotificationSubscription(
        id=str(uuid.uuid4()), user_id=user_id, created_by=user_id, event_type=event_type, channel_type="email",
        target="alerts@example.test", is_active=True,
    )
    db.add(subscription)
    await db.commit()
    return subscription.id


async def _deliveries(db, subscription_id: str) -> list[NotificationDeliveryLog]:
    return list((await db.execute(select(NotificationDeliveryLog).where(
        NotificationDeliveryLog.subscription_id == subscription_id))).scalars())


async def _stored(db, user_id: str, notification_type: str) -> list[Notification]:
    return list((await db.execute(select(Notification).where(
        Notification.user_id == user_id, Notification.type == notification_type))).scalars())


@pytest.mark.asyncio
async def test_an_expiring_secret_is_stored_in_app_and_queued_for_outbound_delivery(db, auth_user):
    subscription_id = await _subscribe(db, auth_user.id, "secret.expiring")
    await set_secret_value(db, tool_name="jira", field_name="api_token", project_id=None, value="top-secret",
                           expires_at=utc_now() + timedelta(days=10))
    await db.commit()

    await process_secret_expiry_alerts(db, alert_before_days=30)
    await process_secret_expiry_alerts(db, alert_before_days=30)

    [notification] = await _stored(db, auth_user.id, "secret.expiring")
    [delivery] = await _deliveries(db, subscription_id)
    assert (delivery.notification_id, delivery.status) == (notification.id, "pending")
    assert delivery.subject == "Secret expires soon: jira.api_token"
    assert '"tool_name": "jira"' in delivery.payload_json and "top-secret" not in delivery.payload_json


@pytest.mark.asyncio
async def test_a_rollback_by_the_caller_drops_the_notification_and_its_delivery(db, auth_user):
    user_id = auth_user.id
    subscription_id = await _subscribe(db, user_id, "problem.raised")

    await create_notification(db, user_id=user_id, notification_type="problem.raised", title="Run loops")
    assert len(await _deliveries(db, subscription_id)) == 1
    await db.rollback()

    assert await _deliveries(db, subscription_id) == []
    assert await _stored(db, user_id, "problem.raised") == []


@pytest.mark.asyncio
async def test_in_app_switched_off_still_queues_the_outbound_delivery(db, auth_user):
    subscription_id = await _subscribe(db, auth_user.id, "problem.raised")
    preference = await db.get(NotificationPreference, auth_user.id) or NotificationPreference(user_id=auth_user.id)
    preference.in_app_enabled = False
    db.add(preference)
    await db.commit()

    created = await create_notification(db, user_id=auth_user.id, notification_type="problem.raised", title="Loops")

    [delivery] = await _deliveries(db, subscription_id)
    assert created is None and delivery.notification_id is None


@pytest.mark.asyncio
async def test_a_queued_delivery_carries_no_fence(db, auth_user):
    subscription_id = await _subscribe(db, auth_user.id, "problem.raised")
    fenced = untrusted_section("alert", "Disk is full.", source="the alert source")

    await create_notification(db, user_id=auth_user.id, notification_type="problem.raised", title="Alert",
                              body=fenced, payload={"detail": fenced})

    [delivery] = await _deliveries(db, subscription_id)
    assert delivery.body == "Disk is full." and "<<<" not in delivery.payload_json


@pytest.mark.asyncio
async def test_unread_only_lists_exactly_the_own_unread_notifications(client, auth_headers, db, auth_user):
    read = await create_notification(db, user_id=auth_user.id, notification_type="problem.raised", title="Read")
    unread = await create_notification(db, user_id=auth_user.id, notification_type="problem.raised", title="Unread")
    await mark_notification_read(db, notification_id=read.id, current_user=auth_user)

    listed = {row["id"] for row in await list_notifications(db, current_user=auth_user, unread_only=True)}
    everything = {row["id"] for row in await list_notifications(db, current_user=auth_user)}
    response = await client.get("/api/v1/notifications", params={"unread_only": "true"}, headers=auth_headers)

    assert unread.id in listed and read.id not in listed
    assert {read.id, unread.id} <= everything
    assert response.status_code == 200, response.text
    assert unread.id in {row["id"] for row in response.json()}
    assert not any(row["is_read"] for row in response.json())
