"""Attention signals for what a delivered Work Item change may reach beyond its own files: leads to review, not proof.
They come from recorded dependencies of the published code graph, never from names or similarity."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import urlencode

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.services.code_intelligence.workspace_change_impact import MAX_CHANGED_FILES, get_workspace_change_impact

CROSS_REPO_IMPACT = "cross_repo_impact"
DOCUMENTATION_DRIFT = "documentation_drift"
DOCUMENT_SUFFIXES = (".md", ".markdown", ".mdx", ".rst", ".adoc")

# Direct dependents and one step further. Longer chains are rarely a reason to interrupt somebody.
IMPACT_DEPTH = 2
MAX_SIGNALS_PER_KIND = 10
MAX_AFFECTED_EVIDENCE = 10
MAX_CHANGE_EVIDENCE = 5
# With one of these the report does not list every changed file, so "not part of the change" cannot be stated.
_INCOMPLETE_CHANGE = frozenset({"commit_limit", "file_limit", "history_limit"})

File = tuple[str, str]


# ``report`` is the ``get_delivery_trace`` result of one Work Item. The caller has authorized ``user`` for the
# Workspace, the Work Item and every repository id.
async def impact_signals(
    db: AsyncSession, user: User, workspace_id: str, repository_ids: Iterable[str], report: Mapping[str, Any]
) -> list[dict[str, Any]]:
    ids = list(dict.fromkeys(repository_ids))
    item_id = report.get("work_item_id")
    if report.get("status") != "direct_evidence" or not item_id:
        return []
    commits = [row for row in report.get("commits", ()) if row["repository"] in ids]
    changed = {(row["repository"], path) for row in commits for path in row["files"]}
    locations = {
        (row["repository"], row["revision"], path) for row in commits for path in row["files"] if not _document(path)
    }
    if not locations:
        return []

    impact = await get_workspace_change_impact(
        db, workspace_id=workspace_id, repository_ids=ids, files=sorted(locations)[:MAX_CHANGED_FILES],
        depth=IMPACT_DEPTH, include_insights=False,
    )
    analyzed = {(row["repository"], row["path"]) for row in impact["analyzed_files"]}
    affected = {(row["repository"], row["path"]) for row in impact["affected_files"]} - changed
    names = {row["id"]: row["name"] for row in impact["repositories"]}
    change = _Change(commits, analyzed, names, "/chat?" + urlencode({"area": "work", "work_item_id": item_id}))

    # A repository that the work item changes too may be affected by its own files only, so it proves no crossing.
    origins = {repository for repository, _ in changed}
    code = {row for row in affected if not _document(row[1]) and row[0] not in origins}
    signals = [_cross_repo(change, *group) for group in _by_repository(code, names)]
    if _INCOMPLETE_CHANGE.isdisjoint(report.get("limits_reached", ())):
        documents = {row for row in affected if _document(row[1])}
        signals += [_drift(change, *group) for group in _by_repository(documents, names)]
    return signals


# The analyzed code files of the work item and the commits that touched them, ready to be cited.
class _Change:
    def __init__(
        self, commits: list[Mapping[str, Any]], analyzed: set[File], names: Mapping[str, str], href: str
    ) -> None:
        self.names, self.href = names, href
        self.files = sorted(analyzed, key=lambda row: (names[row[0]], row))
        # The report lists the newest commit first.
        self.commits = [
            (row["repository"], row["commit"]) for row in commits
            if any((row["repository"], path) in analyzed for path in row["files"])
        ]

    def origin(self) -> str:
        found = list(dict.fromkeys(self.names[repository] for repository, _ in self.files))
        return found[0] if len(found) == 1 else f"{len(found)} repositories"

    def signal(self, kind: str, repository: str, paths: list[str], *, subject: str, reason: str) -> dict[str, Any]:
        evidence = [f"{self.names[repository]}: {path}" for path in paths[:MAX_AFFECTED_EVIDENCE]]
        evidence += [f"{self.names[key]}: {path}" for key, path in self.files[:MAX_CHANGE_EVIDENCE]]
        evidence += [f"{self.names[key]}@{commit}" for key, commit in self.commits[:MAX_CHANGE_EVIDENCE]]
        # Built from complete lists and ids, without the graph revision: a new index of the same facts is no news.
        facts = [kind, repository, paths, sorted(self.files), sorted(self.commits)]
        return {
            "kind": kind,
            "subject": subject,
            "reason": reason,
            "evidence": evidence,
            "href": self.href,
            "version": hashlib.sha256(json.dumps(facts).encode()).hexdigest()[:32],
        }


def _cross_repo(change: _Change, repository: str, paths: list[str]) -> dict[str, Any]:
    name = change.names[repository]
    return change.signal(
        CROSS_REPO_IMPACT, repository, paths,
        subject=f"Change in {change.origin()} may affect {name}",
        reason=f"The code graph records that {_count(paths, 'file')} in {name} "
               f"{'depends' if len(paths) == 1 else 'depend'} on the changed code. "
               "No commit linked to this work item was found there.",
    )


def _drift(change: _Change, repository: str, paths: list[str]) -> dict[str, Any]:
    name = change.names[repository]
    return change.signal(
        DOCUMENTATION_DRIFT, repository, paths,
        subject=f"Documentation in {name} may need an update",
        reason=f"{_count(paths, 'document')} {'refers' if len(paths) == 1 else 'refer'} to the changed code, directly "
               "or through one other file, and no commit linked to this work item was found for "
               f"{'it' if len(paths) == 1 else 'them'}.",
    )


def _by_repository(files: Iterable[File], names: Mapping[str, str]) -> list[tuple[str, list[str]]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for repository, path in sorted(files):
        groups[repository].append(path)
    return sorted(groups.items(), key=lambda group: (names[group[0]], group[0]))[:MAX_SIGNALS_PER_KIND]


def _document(path: str) -> bool:
    return path.lower().endswith(DOCUMENT_SUFFIXES)


def _count(paths: list[str], noun: str) -> str:
    return f"{len(paths)} {noun}{'' if len(paths) == 1 else 's'}"


__all__ = ["CROSS_REPO_IMPACT", "DOCUMENTATION_DRIFT", "impact_signals"]
