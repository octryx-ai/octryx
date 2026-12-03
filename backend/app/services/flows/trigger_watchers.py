"""Connector watcher calls as trigger events: a call that proved the watcher's secret emits
connector.<connector>.<event type>; the types a Workspace can bind come from its watchers and their start rules."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import ConnectorWatcher, ConnectorWatcherEvent, ConnectorWatcherRule
from .trigger_catalog import EventType, register_event_family
from .trigger_outbox import emit_event

PREFIX = "connector"
LIMITED = "its connector watcher reached the starts per hour it allows"
_UNSAFE = re.compile(r"[^a-z0-9_.-]+")


def _part(value: Any) -> str:
    return _UNSAFE.sub("_", str(value or "").strip().lower()).strip("._") or "event"


def event_type_of(connector_name: Any, event_type: Any) -> str:
    return f"{PREFIX}.{_part(connector_name)}.{_part(event_type)}"


def _data(event: ConnectorWatcherEvent) -> dict[str, Any]:
    normalized = dict(event.normalized_json or {})
    scope = dict(event.scope_json or {})
    title = next((str(normalized[key]) for key in ("title", "summary", "name") if isinstance(
        normalized.get(key), str) and normalized[key].strip()), str(event.event_type or ""))
    data = {"id": event.external_id, "title": title[:300], "kind": event.event_type, "actor": event.actor,
            "connector": event.connector_name, "connector_instance": event.connector_instance,
            "repository": scope.get("repository"), "branch": scope.get("branch"), "watcher_event_id": event.id,
            "occurred": event.occurred_at.isoformat() if event.occurred_at else None}
    return {key: value for key, value in data.items() if isinstance(value, str) and value}


def _subject(event: ConnectorWatcherEvent) -> str | None:
    # The object the event is about (an issue, a pull request, a page, a repository's branch), never the occurrence:
    # a flow's own write-back to it is the same subject, so the per-subject guard holds.
    normalized, scope = dict(event.normalized_json or {}), dict(event.scope_json or {})
    issue = dict(normalized.get("issue") or {}).get("key")
    pull = dict(normalized.get("bitbucket") or {}).get("pull_request_id")
    keys = scope.get("work_item_keys") if isinstance(scope.get("work_item_keys"), list) else []
    for kind, value in (("issue", issue), ("pull_request", f"{scope.get('repository') or ''}#{pull}" if pull else None),
                        ("page", scope.get("page_id")), ("work_item", keys[0] if keys else None),
                        ("ref", f"{scope['repository']}@{scope.get('branch') or ''}" if scope.get("repository")
                         else None)):
        if value:
            return f"{kind}:{value}"[:200]
    return None


def starts_per_hour(watcher: ConnectorWatcher) -> int:
    from ..inbound_alerts.admission import DEFAULT_RATE_LIMIT_PER_HOUR

    configured = dict(watcher.webhook_json or {}).get("max_starts_per_hour")
    return configured if isinstance(configured, int) and configured > 0 else DEFAULT_RATE_LIMIT_PER_HOUR


async def watcher_refusal(db: AsyncSession, event: Any) -> str | None:
    # Like a webhook's: the flows a watcher starts stay under its hourly bound, whatever their own caps.
    from datetime import timedelta

    from sqlalchemy import func

    from ...models import TriggerDelivery, TriggerEvent
    from ...time_utils import utc_now
    from .trigger_delivery import STARTED

    if not str(event.dedupe_key or "").startswith("watcher:"):
        return None
    watcher = await db.get(ConnectorWatcher, event.source) if event.source else None
    if watcher is None or watcher.project_id != event.project_id:
        return None
    started = await db.scalar(select(func.count()).select_from(TriggerDelivery).join(
        TriggerEvent, TriggerEvent.id == TriggerDelivery.event_id).where(
        TriggerEvent.source == watcher.id, TriggerEvent.dedupe_key.like(f"watcher:{watcher.id}:%"),
        TriggerDelivery.state == STARTED, TriggerDelivery.created_at >= utc_now() - timedelta(hours=1)))
    return LIMITED if int(started or 0) >= starts_per_hour(watcher) else None


async def emit_watcher_event(db: AsyncSession, watcher: ConnectorWatcher, event: ConnectorWatcherEvent) -> str | None:
    if not watcher.project_id or event.status in {"duplicate", "rate_limited"}:
        return None
    occurrence = event.external_id or event.payload_hash
    return await emit_event(
        db, workspace_id=watcher.project_id, type=event_type_of(watcher.connector_name, event.event_type),
        source=watcher.id, subject_kind="connector_event", subject_id=_subject(event) or str(occurrence or event.id),
        dedupe_key=f"watcher:{watcher.id}:{_part(event.event_type)}:{occurrence or event.id}", external=True,
        verified="secret", data=_data(event))


def _starts_workflow(rule: ConnectorWatcherRule) -> bool:
    actions = rule.actions_json if isinstance(rule.actions_json, list) else []
    return any((item if isinstance(item, str) else dict(item or {}).get("type")) == "start_workflow"
               for item in actions)


async def _watcher_types(db: AsyncSession, workspace_id: str) -> list[EventType]:
    watchers = (await db.execute(select(ConnectorWatcher).where(
        ConnectorWatcher.project_id == workspace_id, ConnectorWatcher.is_active.is_(True),
        ConnectorWatcher.mode.in_(("webhook", "hybrid"))))).scalars().all()
    named: dict[str, set[str]] = {}
    for watcher in watchers:
        for event_type in watcher.event_types_json or []:
            named.setdefault(event_type_of(watcher.connector_name, event_type), set()).add(watcher.id)
    # A rule that wanted to start a workflow on these events offers them as a When the flow's author can bind.
    rules = (await db.execute(select(ConnectorWatcherRule).where(
        or_(ConnectorWatcherRule.project_id == workspace_id, ConnectorWatcherRule.project_id.is_(None)),
        ConnectorWatcherRule.is_active.is_(True)))).scalars().all()
    for rule in rules:
        if not _starts_workflow(rule):
            continue
        for watcher in watchers:
            if rule.connector_name and rule.connector_name != watcher.connector_name:
                continue
            for event_type in rule.event_types_json or []:
                named.setdefault(event_type_of(watcher.connector_name, event_type), set()).add(watcher.id)
    return [EventType(type_, f"{type_.split('.', 2)[1]}: {type_.split('.', 2)[2]} (connector watcher)",
                      "connector_event", filterable=("kind", "text"), external=True, sources=tuple(sorted(ids)))
            for type_, ids in named.items()]


register_event_family(PREFIX, _watcher_types)

__all__ = ["LIMITED", "PREFIX", "emit_watcher_event", "event_type_of", "starts_per_hour", "watcher_refusal"]
