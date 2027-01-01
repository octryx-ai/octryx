"""Per-person evidence cards. Recheck permissions on each read, never send these to a push channel."""

from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter
from time import monotonic

from octryx_code_intelligence.delivery_signals import delivery_signals
from sqlalchemy import select

from ...models import Project, Session, WorkflowRun, WorkItem
from ..code_intelligence.delivery_trace import get_delivery_trace
from ..code_intelligence.snapshot_history import history_cache
from ..knowledge.access.authorization import authorize_workspace
from ..knowledge.ledger.errors import EvidenceLedgerError
from .impact_signals import impact_signals
from .knowledge_signals import knowledge_signals
from .requests import action
from .responsibility import responsible_for
from .signal_candidates import candidates
from .signal_coverage import incomplete

logger = logging.getLogger(__name__)
_PRIORITY = ("effect_failed", "job_failed", "decision_conflict", "delivery_drift", "cross_repo_impact",
             "delivery_gap", "evidence_changed", "documentation_drift", "evidence_expired", "knowledge_gap",
             "delivery_evidence_gap", "effect_unknown")


# Observation time and input order never re-arm a dismissal. Material evidence does.
def cards(workspace, name, signals, dismissed, *, limit=8, status=None):
    unique = {}
    for signal in signals:
        kind = signal["kind"]
        if kind not in _PRIORITY or not signal.get("evidence") or not signal["href"].startswith("/chat?"):
            continue
        evidence = sorted(set(signal["evidence"]))
        identity = [workspace, kind, signal["href"], signal["version"], evidence]
        fingerprint = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        key = "signal:" + fingerprint
        unique[key] = {
            "key": key, "kind": "problem", "id": fingerprint, "title": signal["subject"][:220],
            "subtitle": name, "text": signal["reason"][:600], "severity": "warning",
            "created_at": signal.get("observed_at"),
            "workspace": {"id": workspace, "name": name}, "session_id": None, "run": None, "work_item": None,
            "link": {"href": signal["href"], "label": "Review evidence"},
            "signal": {"kind": kind, "evidence": evidence[:12],
                       **{k: signal[k] for k in ("desired", "actual") if signal.get(k)}},
            "actions": [action("dismiss", "Hide for 7 days", path="/api/v1/attention/dismiss", body={"key": key})],
        }
    seen = Counter()
    result = []
    for key in sorted(unique, key=lambda k: (_PRIORITY.index(unique[k]["signal"]["kind"]), k)):
        kind = unique[key]["signal"]["kind"]
        if seen[kind] < 2:
            result.append(unique[key])
            seen[kind] += 1
    if any(key not in dismissed for key in unique.keys() - {card["key"] for card in result[:limit]}):
        incomplete(status, "limit")
    return [card for card in result[:limit] if card["key"] not in dismissed]


async def _recent(db, user):
    sessions = select(Session.project_id).where(
        Session.user_id == user.id, Session.project_id.is_not(None),
    ).order_by(Session.last_activity_at.desc().nullslast()).limit(10)
    runs = select(WorkflowRun.project_id).where(
        (WorkflowRun.requested_by == user.id) | (WorkflowRun.responsible_user_id == user.id),
        WorkflowRun.project_id.is_not(None),
    ).order_by(WorkflowRun.updated_at.desc()).limit(10)
    assigned = select(WorkItem.project_id).where(
        await responsible_for(db, user), WorkItem.project_id.is_not(None),
    ).order_by(WorkItem.updated_at.desc()).limit(10)
    sources = [list(await db.scalars(query)) for query in (sessions, runs, assigned)]
    return list(dict.fromkeys(group[i] for i in range(10) for group in sources if i < len(group)))[:3]


async def _work(db, user, auth, *, limit, deadline, status):
    repos, items = await candidates(db, user, auth, limit + 1, status=status)
    if len(items) > limit:
        incomplete(status, "limit")
        items = items[:limit]
    signals = []
    for item in items:
        if monotonic() >= deadline:
            incomplete(status, "timeout")
            break
        report = await get_delivery_trace(db, user, workspace_id=auth.project_id,
                                          repository_ids=repos, work_item_key=item.source_key)
        if report.get("limits_reached"):
            incomplete(status, "limit")
        if report.get("delivery_status") in {"partial", "revision_mismatch", "historical", "no_matching_observation"}:
            incomplete(status, "source")
        if report.get("work_item_id") != item.id:
            incomplete(status, "source")
            continue
        closed = item.work_state in {"done", "closed"} or (item.source_status or "").casefold() in {"closed", "done"}
        signals.extend(delivery_signals(report, closed=closed))
        if monotonic() >= deadline:
            incomplete(status, "timeout")
            break
        try:
            async with db.begin_nested():
                signals.extend(await impact_signals(db, user, auth.project_id, repos, report))
        except Exception as exc:  # the delivery signals still show without impact hints
            incomplete(status, "source")
            logger.warning("Impact hints unavailable (%s)", type(exc).__name__)
    return signals


async def signal_entries(db, user, dismissed, workspace_id=None, *, status=None):
    status = {} if status is None else status
    if not user.is_active:
        return []
    entries = []
    deadline = monotonic() + (12 if workspace_id else 2)
    for workspace in [workspace_id] if workspace_id else await _recent(db, user):
        if monotonic() >= deadline:
            incomplete(status, "timeout")
            break
        try:
            auth = await authorize_workspace(db, current_user=user, workspace_id=workspace)
        except EvidenceLedgerError:
            continue
        name = await db.scalar(select(Project.name).where(Project.id == auth.project_id))
        signals = []
        for provider in ("work", "knowledge"):
            if monotonic() >= deadline:
                incomplete(status, "timeout")
                break
            try:
                async with db.begin_nested():
                    if provider == "knowledge":
                        signals.extend(await knowledge_signals(db, user, auth.project_id, status=status))
                    else:
                        with history_cache():
                            signals.extend(await _work(db, user, auth, limit=5 if workspace_id else 2,
                                                       deadline=deadline, status=status))
            except Exception as exc:  # one failed provider never hides the signals of the other
                incomplete(status, "source")
                logger.warning("Attention provider %s unavailable (%s)", provider, type(exc).__name__)
        if monotonic() >= deadline:
            incomplete(status, "timeout")
        entries.extend(cards(auth.project_id, name, signals, dismissed, limit=12 if workspace_id else 3, status=status))
    return entries
