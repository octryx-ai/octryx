from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import (
    AuditLog,
    ConnectorWatcher,
    ConnectorWatcherEvent,
    ConnectorWatcherRule,
    ConnectorWatcherRuleDecision,
    User,
)
from .connector_watcher_rule_logic import (
    evaluate_rule_for_payload,
    matching_rules_for_event,
    normalize_rule_definition,
    serialize_connector_watcher_rule,
    serialize_connector_watcher_rule_decision,
)
from .connector_watcher_scope import WatcherScope, require_record, require_write_scope, scope_filter
from .secure_work.work_item_values import blank_to_none


async def list_connector_watcher_rules(
    db: AsyncSession,
    *,
    scope: WatcherScope,
    project_id: str | None = None,
    include_inactive: bool = False,
) -> list[dict[str, Any]]:
    stmt = select(ConnectorWatcherRule).where(scope_filter(ConnectorWatcherRule.project_id, scope, project_id))
    if not include_inactive:
        stmt = stmt.where(ConnectorWatcherRule.is_active.is_(True))
    rows = (
        (await db.execute(stmt.order_by(ConnectorWatcherRule.priority.asc(), ConnectorWatcherRule.name.asc())))
        .scalars()
        .all()
    )
    return [serialize_connector_watcher_rule(row) for row in rows]


async def create_connector_watcher_rule(
    db: AsyncSession,
    *,
    current_user: User,
    scope: WatcherScope,
    payload: dict[str, Any],
) -> dict[str, Any]:
    normalized = await _normalized_rule_payload(db, current_user, scope, payload)
    rule = ConnectorWatcherRule(**normalized, created_by=current_user.id, updated_by=current_user.id)
    db.add(rule)
    db.add(
        _audit(
            current_user.id,
            "connector_watcher_rule.created",
            "connector_watcher_rule",
            rule.id,
            {"name": rule.name},
        project_id=rule.project_id,
        )
    )
    await db.flush()
    return serialize_connector_watcher_rule(rule)


async def update_connector_watcher_rule(
    db: AsyncSession,
    *,
    rule_id: str,
    current_user: User,
    scope: WatcherScope,
    payload: dict[str, Any],
) -> dict[str, Any]:
    rule = await _get_rule(db, rule_id, scope=scope)
    normalized = await _normalized_rule_payload(db, current_user, scope, payload)
    for key, value in normalized.items():
        setattr(rule, key, value)
    rule.updated_by = current_user.id
    db.add(
        _audit(
            current_user.id,
            "connector_watcher_rule.updated",
            "connector_watcher_rule",
            rule.id,
            {"name": rule.name},
        project_id=rule.project_id,
        )
    )
    await db.flush()
    return serialize_connector_watcher_rule(rule)


async def test_connector_watcher_rule(
    db: AsyncSession,
    *,
    rule_id: str,
    scope: WatcherScope,
    payload: dict[str, Any],
) -> dict[str, Any]:
    rule = await _get_rule(db, rule_id, scope=scope)
    evaluation = evaluate_rule_for_payload(rule, payload)
    return {
        "rule": serialize_connector_watcher_rule(rule),
        "matched": evaluation.matched,
        "decision": evaluation.decision,
        "reasons": evaluation.reasons,
        "actions": evaluation.actions,
        "action_results": evaluation.action_results,
    }


async def evaluate_connector_watcher_rules_for_event(
    db: AsyncSession,
    *,
    watcher: ConnectorWatcher,
    event: ConnectorWatcherEvent,
) -> list[dict[str, Any]]:
    stmt = select(ConnectorWatcherRule).where(ConnectorWatcherRule.is_active.is_(True))
    stmt = stmt.where(
        (ConnectorWatcherRule.project_id == watcher.project_id) | (ConnectorWatcherRule.project_id.is_(None))
    )
    stmt = stmt.order_by(ConnectorWatcherRule.priority.asc(), ConnectorWatcherRule.name.asc())
    rules = (await db.execute(stmt)).scalars().all()
    decisions: list[ConnectorWatcherRuleDecision] = []
    summaries: list[dict[str, Any]] = []
    for rule, evaluation in matching_rules_for_event(rules, watcher=watcher, event=event):
        row = ConnectorWatcherRuleDecision(
            rule_id=rule.id,
            event_id=event.id,
            watcher_id=watcher.id,
            project_id=watcher.project_id,
            decision=evaluation.decision,
            matched=True,
            actions_json=evaluation.actions,
            reasons_json=evaluation.reasons,
            action_results_json=evaluation.action_results,
            audit_json={
                "connector_name": watcher.connector_name,
                "connector_instance": watcher.connector_instance,
                "event_type": event.event_type,
                "external_id": event.external_id,
            },
        )
        db.add(row)
        db.add(
            _audit(
                rule.created_by,
                "connector_watcher_rule.decision",
                "connector_watcher_event",
                event.id,
                row.audit_json,
            project_id=watcher.project_id,
            )
        )
        decisions.append(row)
    await db.flush()
    for row in decisions:
        summaries.append(serialize_connector_watcher_rule_decision(row))
    event.processing_result_json = {
        **dict(event.processing_result_json or {}),
        "rule_decisions": summaries,
        "rule_decision_count": len(summaries),
    }
    return summaries


async def list_connector_watcher_rule_decisions(
    db: AsyncSession,
    *,
    scope: WatcherScope,
    event_id: str | None = None,
    rule_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    decision = ConnectorWatcherRuleDecision
    stmt = select(decision).where(scope_filter(decision.project_id, scope, None))
    if event_id:
        stmt = stmt.where(ConnectorWatcherRuleDecision.event_id == event_id)
    if rule_id:
        stmt = stmt.where(ConnectorWatcherRuleDecision.rule_id == rule_id)
    rows = (
        (await db.execute(stmt.order_by(ConnectorWatcherRuleDecision.created_at.desc()).limit(max(1, min(limit, 500)))))
        .scalars()
        .all()
    )
    return [serialize_connector_watcher_rule_decision(row) for row in rows]


async def _normalized_rule_payload(
    db: AsyncSession, current_user: User, scope: WatcherScope, payload: dict[str, Any]
) -> dict[str, Any]:
    project_id = blank_to_none(payload.get("project_id"))
    await require_write_scope(db, current_user, scope, project_id)
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    return {"project_id": project_id, "name": name[:220], **normalize_rule_definition(payload)}


async def _get_rule(db: AsyncSession, rule_id: str, *, scope: WatcherScope) -> ConnectorWatcherRule:
    # A foreign rule answers like a missing one (404).
    return require_record(await db.get(ConnectorWatcherRule, rule_id), scope, "Connector watcher rule not found")


def _audit(
    user_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict[str, Any],
    *,
    project_id: str | None,
) -> AuditLog:
    return AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        project_id=project_id,
        details=details,
    )
