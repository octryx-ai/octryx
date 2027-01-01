"""The change a workflow run made, bound to the revisions it was read at (see ``change-api.md``)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from hashlib import sha256
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User, WorkflowRun
from .change_view_access import RunRepositories, RunRepository, run_repositories
from .change_view_files import LineBudget, files_view
from .change_view_source import RunChange, has_change_record, recorded_change
from .records import WorkflowRunError

MAX_REPOSITORIES = 20


def _requested(repository_ids: Sequence[str]) -> list[str]:
    if isinstance(repository_ids, str) or not all(isinstance(item, str) and item.strip() for item in repository_ids):
        raise WorkflowRunError("repository_ids_invalid", "Repository ids must be a list of ids.", 422)
    ids = list(dict.fromkeys(item.strip() for item in repository_ids))
    if not ids:
        raise WorkflowRunError("repository_ids_required", "Name the repositories whose change you want to see.", 422)
    if len(ids) > MAX_REPOSITORIES:
        raise WorkflowRunError("too_many_repositories", f"Name at most {MAX_REPOSITORIES} repositories.", 422)
    return ids


def _digest(value: list[Any]) -> str:
    return "sha256:" + sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def _checkout_identity(repository: RunRepository, run: WorkflowRun, change: RunChange) -> list[Any]:
    return [repository.record.id, run.id, change.state, change.reason, change.source, change.base, change.head,
            change.recorded_head, change.patch_digest, list(change.uncertainties)]


def _revision(run_id: str, found: RunRepositories,
              changes: list[tuple[RunRepository, WorkflowRun, RunChange]]) -> str:
    # The offer can change even when the selected checkouts have not moved.
    offered = [[key, item.reference, any(map(has_change_record, item.runs))] for key, item in found.by_id.items()]
    return _digest([run_id, found.complete, offered, [_checkout_identity(*change) for change in changes]])


def _checkout_view(repository: RunRepository, run: WorkflowRun, change: RunChange,
                   budget: LineBudget) -> dict[str, Any]:
    # Its own revision: selecting another repository moves the view's revision, but not this checkout's.
    return {"repository_id": repository.record.id, "repository": repository.reference, "run_id": run.id,
            "revision": _digest(_checkout_identity(repository, run, change)),
            "state": change.state, "reason": change.reason, "source": change.source, "base": change.base,
            "head": change.head, "recorded_head": change.recorded_head, "uncertainties": list(change.uncertainties),
            **files_view(change.files, budget)}


def _views(changes: list[tuple[RunRepository, WorkflowRun, RunChange]]) -> list[dict[str, Any]]:
    budget = LineBudget()
    return [_checkout_view(repository, run, change, budget) for repository, run, change in changes]


async def change_view_repositories(db: AsyncSession, run_id: str, user: User) -> dict[str, Any]:
    found = await run_repositories(db, run_id, user)
    return {"run_id": run_id, "complete": found.complete,
            "repositories": [{"repository_id": key, "repository": item.reference,
                              "has_change_record": any(map(has_change_record, item.runs))}
                             for key, item in found.by_id.items()]}


async def change_view(db: AsyncSession, run_id: str, user: User, *, repository_ids: Sequence[str],
                      expected_revision: str | None = None) -> dict[str, Any]:
    # The run first: a person without access learns nothing from how the rest of the request is judged.
    found = await run_repositories(db, run_id, user)
    ids = _requested(repository_ids)
    if any(item not in found.by_id for item in ids):
        # One answer for an unknown, a foreign and a closed repository, and never a view without the refused one.
        raise WorkflowRunError("unknown_repository", "A named repository is not available on this run.", 404)
    changes = []
    for repository in (found.by_id[item] for item in ids):
        # Sub-runs of one repository are separate changes. Without any record one run stands for "unavailable".
        for run in [run for run in repository.runs if has_change_record(run)] or repository.runs[:1]:
            changes.append((repository, run, await recorded_change(db, run)))
    revision = _revision(run_id, found, changes)
    if expected_revision is not None and expected_revision != revision:
        raise WorkflowRunError("change_view_stale", "The change is no longer the one you opened. Load it again.", 409)
    return {"run_id": run_id, "revision": revision, "complete": found.complete,
            "repository_count": len(found.by_id), "checkouts": await asyncio.to_thread(_views, changes)}


__all__ = ["change_view", "change_view_repositories"]
