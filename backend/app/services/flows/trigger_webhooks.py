"""Signed webhook calls as trigger events: an alert, a pull request, a build or a source change, read into normalized
fields (the raw payload stays on the WebhookEvent) and emitted in the call's own transaction."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...connector_registry import provider_modules
from ...models.integration.webhook import Webhook
from ..inbound_alert_format import RUN_EVENT_SOURCE_TYPES, SOURCE_LABELS, normalize_alert
from ..pull_request_events import pull_request_event
from .trigger_catalog import EventType, register_event_type
from .trigger_outbox import emit_event

ALERT_RECEIVED = "alert.received"
PR_OPENED, PR_UPDATED, PR_MERGED, PR_CLOSED = (
    "git.pull_request.opened", "git.pull_request.updated", "git.pull_request.merged", "git.pull_request.closed")
BUILD_PASSED, BUILD_FAILED = "ci.build.passed", "ci.build.failed"
PR_SOURCE, CI_SOURCE = "scm_pull_request", "ci_build"
_TRIGGERS = {}
for _hook in provider_modules("webhook_trigger", point="workflow.webhook").values():
    if (
        _hook.SOURCE not in SOURCE_LABELS
        or _hook.SOURCE in _TRIGGERS
        or _hook.SOURCE in RUN_EVENT_SOURCE_TYPES | {"generic"}
    ):
        raise ValueError(f"Invalid webhook trigger source {_hook.SOURCE}")
    _TRIGGERS[_hook.SOURCE] = _hook
# How the call proved it knows the webhook's secret (``signature.verify_call``), in the contract's words.
VERIFIED = {"hmac_timestamped": "hmac", "hmac": "hmac", "bearer": "bearer", "header": "secret"}
# The raw actions a provider sends for a push to an open pull request (everything else the bot reads is an opening).
_PUSHED = frozenset({"synchronize", "update", "pullrequest:updated", "pr:from_ref_updated"})


def _get(data: Any, *path: str) -> Any:
    for key in path:
        data = data.get(key) if isinstance(data, Mapping) else None
    return data


def _text(value: Any, limit: int = 300) -> str:
    return str(value or "").strip()[:limit]


def _header(headers: Mapping[str, str], name: str) -> str:
    return next((str(value) for key, value in headers.items() if key.lower() == name), "")


def _pr_title(payload: Any) -> str:
    return _text(_get(payload, "pull_request", "title") or _get(payload, "object_attributes", "title")
                 or _get(payload, "pullrequest", "title") or _get(payload, "pullRequest", "title"))


def _pull_request(payload: Any, headers: Mapping[str, str]) -> tuple[str, str, dict[str, Any]] | None:
    from ..workflow_runs import watch_events

    opened = pull_request_event(payload, headers)
    if opened is not None:
        raw = {_text(_get(payload, "action")), _text(_get(payload, "object_attributes", "action")),
               _header(headers, "x-event-key"), _text(_get(payload, "eventKey"))}
        provider, _sep, path = opened.repository.partition(":")
        return (PR_UPDATED if raw & _PUSHED else PR_OPENED), f"{opened.repository}#{opened.pr_id}", {
            "title": opened.title, "provider": provider, "repository": path, "number": opened.pr_id,
            "branch": opened.source_branch, "target_branch": opened.target_branch, "link": opened.url}
    watched = watch_events.scm_event(payload, headers)
    if watched is None or watched.condition not in (watch_events.PR_MERGED, watch_events.PR_DECLINED):
        return None
    type_ = PR_MERGED if watched.condition == watch_events.PR_MERGED else PR_CLOSED
    return type_, f"{watched.provider}:{watched.repository}#{watched.pr_id}", {
        "title": _pr_title(payload), "provider": watched.provider, "repository": watched.repository,
        "number": watched.pr_id, "link": watched.pr_url}


def _build(payload: Any, headers: Mapping[str, str]) -> tuple[str, str, dict[str, Any]] | None:
    from ..workflow_runs.watch_events import CI_SUCCEEDED, ci_event

    watched = ci_event(payload, headers)
    if watched is None:
        return None
    state = "passed" if watched.condition == CI_SUCCEEDED else "failed"
    name = watched.workflow or watched.job or watched.repository or "Build"
    subject = f"{watched.provider}:{watched.repository or watched.job}@{watched.sha or watched.build_number}"
    return (BUILD_PASSED if state == "passed" else BUILD_FAILED), subject, {
        "title": f"{name} {state}" + (f" on {watched.branch}" if watched.branch else ""), "status": state,
        "provider": watched.provider, "repository": watched.repository, "branch": watched.branch,
        "sha": watched.sha, "job": watched.job, "workflow": watched.workflow, "build_number": watched.build_number}


def _alert(source_type: str, payload: Any) -> tuple[str, str, dict[str, Any]]:
    alert = normalize_alert(source_type, payload)
    return ALERT_RECEIVED, alert.fingerprint, {
        "id": alert.reference or alert.fingerprint, "title": alert.title, "status": alert.status,
        "severity": alert.severity, "summary": alert.summary}


def read_call(source_type: str, payload: Any, headers: Mapping[str, str]) -> tuple[str, str, dict[str, Any]] | None:
    source_type = source_type or "generic"
    if source_type not in SOURCE_LABELS:
        return None
    if source_type == PR_SOURCE:
        return _pull_request(payload, headers)
    if source_type == CI_SOURCE:
        return _build(payload, headers)
    if source_type in _TRIGGERS:
        return _TRIGGERS[source_type].read(payload)
    return _alert(source_type or "generic", payload)


_SUBJECTS = {ALERT_RECEIVED: "alert", BUILD_PASSED: "build", BUILD_FAILED: "build"}


_SUBJECTS.update({hook.EVENT: hook.SUBJECT for hook in _TRIGGERS.values()})


async def emit_webhook_event(db: AsyncSession, webhook: Webhook, payload: Any, headers: Mapping[str, str], *,
                             method: str | None, delivery_key: str | None, webhook_event_id: str) -> str | None:
    if not webhook.project_id or not delivery_key or method not in VERIFIED:
        return None
    read = read_call(webhook.source_type or "generic", payload, headers)
    if read is None:
        return None
    type_, subject_id, data = read
    data = {key: value for key, value in data.items() if value not in (None, "")}
    return await emit_event(
        db, workspace_id=webhook.project_id, type=type_, source=webhook.id,
        subject_kind=_SUBJECTS.get(type_, "pull_request"), subject_id=subject_id,
        dedupe_key=f"webhook:{webhook.id}:{delivery_key}", external=True, verified=VERIFIED[method],
        data={**data, "source_system": webhook.source_type or "generic", "webhook_id": webhook.id,
              "delivery_id": delivery_key, "webhook_event_id": webhook_event_id})


def _sent_by(source_types: frozenset[str] | None):
    # A webhook type is offered only where the Workspace has a webhook that can send it.
    async def available(db: AsyncSession, workspace_id: str) -> bool:
        rows = (await db.execute(select(Webhook.source_type).where(Webhook.project_id == workspace_id))).scalars()
        kinds = {kind or "generic" for kind in rows} & SOURCE_LABELS.keys()
        if source_types is None:
            return bool(kinds - set(RUN_EVENT_SOURCE_TYPES) - _TRIGGERS.keys())
        return bool(kinds & source_types)

    return available


def register_webhook_events() -> None:
    by_status, by_text = ("status", "text"), ("text",)
    for type_, title, subject, filterable, senders in (
        (ALERT_RECEIVED, "An alert arrives at a webhook", "alert", by_status, None),
        (PR_OPENED, "A pull request is opened", "pull_request", by_text, {PR_SOURCE}),
        (PR_UPDATED, "A pull request gets new commits", "pull_request", by_text, {PR_SOURCE}),
        (PR_MERGED, "A pull request is merged", "pull_request", by_text, {PR_SOURCE}),
        (PR_CLOSED, "A pull request is closed without merging", "pull_request", by_text, {PR_SOURCE}),
        (BUILD_PASSED, "A CI build passes", "build", by_text, {CI_SOURCE}),
        (BUILD_FAILED, "A CI build fails", "build", by_text, {CI_SOURCE}),
        *((h.EVENT, h.TITLE, h.SUBJECT, h.FILTERS, {h.SOURCE}) for h in _TRIGGERS.values()),
    ):
        if senders and not senders.intersection(SOURCE_LABELS):
            continue
        register_event_type(EventType(type_, title, subject, filterable=filterable, external=True),
                            available=_sent_by(frozenset(senders) if senders else None))


register_webhook_events()

__all__ = ["ALERT_RECEIVED", "BUILD_FAILED", "BUILD_PASSED", "PR_CLOSED", "PR_MERGED", "PR_OPENED",
           "PR_UPDATED", "VERIFIED", "emit_webhook_event", "read_call", "register_webhook_events"]
