"""The commits and files whose recorded git lineage names one Work Item, across the selected repositories."""
# A commit counts only when one of its references names exactly this stored item. Titles, subjects and similar keys are
# never compared. Only files that the published snapshot admits have a recorded history, so "no direct evidence" speaks
# of those current files. A commit that only deleted files, or only touched files left out of it, is not covered.

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, NamedTuple

from octryx_code_intelligence.change_evidence import MAX_FILE_COMMITS
from octryx_code_intelligence.git_objects import COMMIT_ID
from octryx_code_intelligence.history import issue_references
from octryx_code_intelligence.lineage import MAX_FILE_ROWS
from octryx_code_intelligence.source_resolution import lookup_keys, matches_source, scoped_keys
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, WorkItem
from app.services.code_intelligence.evidence_origins import repository_origins
from app.services.code_intelligence.revision_evidence import indexed_files, published_repositories
from app.services.code_intelligence.snapshot_history import history_cache, load_history_index, snapshot_revision
from app.services.code_intelligence.storage_runtime import repository_storage_dir
from app.services.code_intelligence.work_evidence import NO_REMOTE, Reference, Remote, items_named_by
from app.services.code_intelligence.workspace_graph import describe_repositories
from app.services.code_intelligence.workspace_scope import RepositoryGraph, WorkspaceScope, load_workspace_scope
from app.services.work_item_scope import work_scope_project_ids

MAX_COMMITS = 200
MAX_COMMIT_FILES = 100
# What every answer covers: the files of the published snapshot whose history was recorded.
EVIDENCE_SCOPE = "admitted_current_files"


class _Item(NamedTuple):
    id: str
    key: str
    type: str
    instance: str
    project_key: str | None
    url: str | None


class _Mention(NamedTuple):
    commit: str
    date: str
    basis: str
    path: str
    digest: str
    reference: str


@dataclass(frozen=True)
class _History:
    mentions: tuple[_Mention, ...]
    lineage_complete: bool
    # The evidence to state when no commit names the item.
    absence: str


@dataclass(frozen=True)
class _Finding:
    evidence: str
    commits: tuple[dict[str, Any], ...] = ()
    lineage_complete: bool = False


async def get_work_item_changes(
    db: AsyncSession, user: User, *, workspace_id: str, repository_ids: Iterable[str], work_item_key: str
) -> dict[str, Any]:
    # Callers authorize the Workspace and the repositories. Work access is checked here.
    scope = await load_workspace_scope(db, workspace_id=workspace_id, repository_ids=repository_ids)
    items = await _work_items(db, user, scope.workspace_id, work_item_key)
    if len(items) != 1:
        return _report(scope, work_item_key, "ambiguous_work_item" if items else "work_item_not_found")
    item = items[0]
    histories, remotes = await _histories(db, scope, item)
    named = {Reference(key, row.reference) for key, history in histories.items() for row in history.mentions}
    owners = await items_named_by(db, scope.workspace_id, sorted(named), remotes) if named else {}
    if owners is None:
        return _report(scope, work_item_key, "evidence_unavailable", item_id=item.id, limits={"reference_limit"})
    if any(len(found) > 1 for found in owners.values()):
        return _report(scope, work_item_key, "ambiguous_work_item")

    limits: set[str] = {"repository_limit"} if scope.skipped_ids else set()
    findings = {}
    for graph in scope.graphs:
        history = histories.get(graph.repository_id)
        if history is None:
            findings[graph.repository_id] = _Finding("history_unavailable" if graph.run_id else "not_indexed")
            continue
        rows = [row for row in history.mentions if owners[Reference(graph.repository_id, row.reference)] == [item.id]]
        findings[graph.repository_id] = await _finding(db, scope, graph, history, rows, limits)
    status = _status(scope, findings, limits)
    return _report(scope, work_item_key, status, item_id=item.id, findings=findings, limits=limits)


async def _work_items(db: AsyncSession, user: User, workspace: str, key: str) -> list[_Item]:
    # An item the caller may not read looks exactly like one that does not exist.
    allowed = await work_scope_project_ids(db, user)
    if allowed is not None and workspace not in allowed:
        return []
    rows = await db.execute(
        select(
            WorkItem.id, WorkItem.source_key, WorkItem.source_type, WorkItem.source_instance,
            WorkItem.source_project_key, WorkItem.source_url,
        )
        .where(WorkItem.project_id == workspace, WorkItem.source_key == key)
        .limit(2)
    )
    return [_Item(*row) for row in rows]


async def _histories(
    db: AsyncSession, scope: WorkspaceScope, item: _Item
) -> tuple[dict[str, _History], dict[str, Remote]]:
    repositories = await published_repositories(db, scope)
    origins = await repository_origins(db, scope.workspace_id, list(repositories.values()))
    remotes = {key: Remote(*origin) for key, origin in origins.items()}
    found = {}
    with history_cache():
        for graph in scope.published:
            repo = repositories.get(graph.repository_id)
            # Only a snapshot has a lineage index, and only the one of the published revision describes the graph.
            if repo is None or snapshot_revision(repo) != graph.revision:
                continue
            remote = remotes.get(repo.id, NO_REMOTE)
            if history := await asyncio.to_thread(_read_history, repo.id, graph.revision, item, remote):
                found[repo.id] = history
    return found, remotes


def _read_history(repository_id: str, revision: str, item: _Item, remote: Remote) -> _History | None:
    # One unexpected entry makes the whole index untrusted, which is reported and never read as "nothing found".
    known: dict[str, bool] = {}
    mentions = []
    try:
        data = load_history_index(repository_storage_dir(repository_id) / f"history-{revision}.json")
        if data["revision"] != revision:
            return None
        files = data["files"]
        for path, entry in files.items():
            history = entry["history"]
            rows = [(row, "first_parent") for row in history.get("lineage", [])[:MAX_FILE_ROWS]]
            rows += [(row, "file_history") for row in history["commits"][:MAX_FILE_COMMITS]]
            for row, basis in rows:
                if row["basis"] != basis or not COMMIT_ID.fullmatch(row["commit"]):
                    return None
                date.fromisoformat(row["date"])
                for reference in row["references"]:
                    if reference not in known:
                        known[reference] = _names(reference, item, remote)
                    if known[reference]:
                        mentions.append(
                            _Mention(row["commit"], row["date"], basis, path, entry["digest"], reference))
        complete = bool(files) and all(entry["history"].get("lineage_complete") is True for entry in files.values())
    except (OSError, AttributeError, KeyError, TypeError, ValueError):
        return None
    return _History(tuple(mentions), complete, _absence(known, item, remote, complete))


def _absence(references: Iterable[str], item: _Item, remote: Remote, complete: bool) -> str:
    # Absence is stated only when a commit could have named the item and every recorded history is complete.
    if _origin_unknown(references, item, remote):
        return "origin_unknown"
    if not any(issue_references(text) == [text] for text in (item.key, f"#{item.key}")):
        return "not_checked"  # Histories never hold a key of this form, so they cannot answer for it.
    return "no_direct_evidence" if complete else "history_unavailable"


def _origin_unknown(references: Iterable[str], item: _Item, remote: Remote) -> bool:
    # The number of the item was found, but the tracker that counts it in this repository is not known.
    number = f"#{item.key.rpartition('#')[2]}"
    if not any(text == number or ("/" in text and text.endswith(number)) for text in references):
        return False
    # A known tracker adds the project of the repository to the keys of a bare number.
    return scoped_keys(number, remote_url=remote.url, provider=remote.provider) == lookup_keys(number)


def _names(reference: str, item: _Item, remote: Remote) -> bool:
    # Text that is not exactly one issue reference is never compared, so it cannot reach the result either.
    return issue_references(reference) == [reference] and matches_source(
        reference, remote_url=remote.url, provider=remote.provider, source_key=item.key, source_type=item.type,
        source_instance=item.instance, source_project_key=item.project_key or "", source_url=item.url or "",
    )


async def _finding(
    db: AsyncSession, scope: WorkspaceScope, graph: RepositoryGraph, history: _History, rows: Sequence[_Mention],
    limits: set[str],
) -> _Finding:
    if not rows:
        return _Finding(history.absence, lineage_complete=history.lineage_complete)
    digests = {row.path: row.digest for row in rows}
    current = set(await indexed_files(db, scope, graph.repository_id, digests, limits))
    commits = _commits(graph, [row for row in rows if row.path in current], limits)
    # The item is named, but only for files that the published graph does not hold with the same content.
    evidence = "direct_evidence" if commits else "files_not_current"
    return _Finding(evidence, tuple(commits), history.lineage_complete)


def _commits(graph: RepositoryGraph, rows: Iterable[_Mention], limits: set[str]) -> list[dict[str, Any]]:
    grouped: dict[str, list[_Mention]] = {}
    for row in rows:
        grouped.setdefault(row.commit, []).append(row)
    commits = []
    for commit, found in grouped.items():
        paths = sorted({row.path for row in found})
        if len(paths) > MAX_COMMIT_FILES:
            limits.add("file_limit")
        commits.append({
            "repository": graph.repository_id,
            "revision": graph.revision,
            "commit": commit,
            "date": found[0].date,
            "at_revision": commit == graph.revision,
            "basis": sorted({row.basis for row in found}),
            "references": sorted({row.reference for row in found}),
            "files": paths[:MAX_COMMIT_FILES],
            "file_count": len(paths),
        })
    return commits


def _status(scope: WorkspaceScope, findings: dict[str, _Finding], limits: set[str]) -> str:
    if any(finding.commits for finding in findings.values()):
        return "direct_evidence"
    # Absence is stated only when the recorded history of every requested repository was searched.
    searched = all(finding.evidence == "no_direct_evidence" for finding in findings.values())
    if findings and searched and not limits and not scope.unavailable_ids:
        return "no_direct_evidence"
    return "evidence_unavailable"


def _report(
    scope: WorkspaceScope, key: str, status: str, *, item_id: str | None = None,
    findings: dict[str, _Finding] | None = None, limits: Iterable[str] = (),
) -> dict[str, Any]:
    findings, reached = findings or {}, set(limits)
    commits = [row for finding in findings.values() for row in finding.commits]
    commits.sort(key=lambda row: (row["repository"], row["commit"]))
    commits.sort(key=lambda row: row["date"], reverse=True)
    if len(commits) > MAX_COMMITS:
        reached.add("commit_limit")
    repositories = []
    for row in describe_repositories(scope):
        finding = findings.get(row["id"], _Finding("not_checked"))
        repositories.append({**row, "evidence": finding.evidence, "lineage_complete": finding.lineage_complete})
    return {
        "workspace_id": scope.workspace_id,
        "work_item_key": key,
        "work_item_id": item_id,
        "status": status,
        "evidence_scope": EVIDENCE_SCOPE,
        "repositories": repositories,
        "commits": commits[:MAX_COMMITS],
        "limits_reached": sorted(reached),
    }


__all__ = ["get_work_item_changes"]
