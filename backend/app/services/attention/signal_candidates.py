"""Find candidate work keys. Only the authorized work-item graph can turn a lead into evidence."""

from __future__ import annotations

import asyncio

from sqlalchemy import or_, select

from ...models import CodeRepository, WorkflowRun, WorkItem
from ..code_intelligence.delivery_trace import observed_source_commits
from ..code_intelligence.repository import can_read_repository
from ..code_intelligence.snapshot_history import load_history_index
from ..code_intelligence.storage_runtime import repository_storage_dir
from ..code_intelligence.workspace_scope import MAX_REPOSITORIES
from ..work_item_scope import work_scope_project_ids
from .responsibility import responsible_for
from .signal_coverage import incomplete


def _observed_keys(workspace, revisions):
    coverage = {}
    targets = observed_source_commits(workspace, revisions)
    if len(targets) > 4:
        incomplete(coverage, "limit")
    keys = []
    for repo in list(targets)[:4]:
        revision = revisions[repo]
        if not revision or not revision.isalnum() or len(revision) != 40:
            incomplete(coverage, "source")
            continue
        try:
            index = load_history_index(repository_storage_dir(repo) / f"history-{revision}.json")
            if index["revision"] != revision:
                incomplete(coverage, "source")
                continue
            for entry in index["files"].values():
                history = entry["history"]
                for part in ("lineage", "commits"):
                    for change in history.get(part, []):
                        if change["commit"] in targets[repo]:
                            keys.extend(k for k in change["references"] if isinstance(k, str) and 0 < len(k) <= 220)
                            if len(keys) >= 60:
                                incomplete(coverage, "limit")
                                return list(dict.fromkeys(keys))[:20], coverage
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            incomplete(coverage, "source")
    distinct = list(dict.fromkeys(keys))
    if len(distinct) > 20:
        incomplete(coverage, "limit")
    return distinct[:20], coverage


async def candidates(db, user, auth, limit, *, status=None):
    scope = await work_scope_project_ids(db, user)
    workspace = auth.project_id
    if scope is not None and workspace not in scope:
        return [], []
    rows = await db.scalars(select(CodeRepository).where(
        CodeRepository.project_id == workspace, CodeRepository.is_active.is_(True),
    ).order_by(CodeRepository.id))
    revisions = {r.id: r.last_indexed_commit for r in rows if can_read_repository(r)}
    if not revisions:
        return [], []
    if len(revisions) > MAX_REPOSITORIES:
        incomplete(status, "repositories")
        return [], []
    related = select(WorkflowRun.work_item_id).where(
        WorkflowRun.project_id == workspace,
        or_(WorkflowRun.requested_by == user.id, WorkflowRun.responsible_user_id == user.id),
    )
    mine = or_(
        await responsible_for(db, user), WorkItem.id.in_(related))
    observed = []
    if auth.role in {"admin", "owner"}:
        observed, coverage = await asyncio.to_thread(_observed_keys, workspace, revisions)
        for reason in coverage.get("reasons", []):
            incomplete(status, reason)
    watched = WorkItem.source_key.in_(observed)
    items = await db.scalars(select(WorkItem).where(
        WorkItem.project_id == workspace, or_(mine, watched),
    ).order_by(watched.desc(), WorkItem.updated_at.desc(), WorkItem.id).limit(limit))
    return list(revisions), list(items)
