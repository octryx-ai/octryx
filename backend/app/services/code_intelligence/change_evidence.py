"""History, stated decisions and suggested checks for the changed files of a Workspace."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from typing import Any

from octryx_code_intelligence.change_evidence import history_insights, needs_text, suggested_checks
from octryx_code_intelligence.historical_insights import historical_insights
from octryx_code_intelligence.history import history_anchors
from octryx_code_intelligence.lineage import CHECK_CODES
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphNode, CodeRepository
from app.secret_text import redact_secret_text
from app.services.code_intelligence.contract_checkout import managed_checkout
from app.services.code_intelligence.contract_sources import load_verified_sources
from app.services.code_intelligence.repository import can_read_repository
from app.services.code_intelligence.revision_evidence import historical_index
from app.services.code_intelligence.snapshot_history import load_history_index, snapshot_history, snapshot_revision
from app.services.code_intelligence.storage_runtime import repository_storage_dir
from app.services.code_intelligence.workspace_scope import WorkspaceScope, scoped_rows
from app.services.secret_scan import contains_secret

MAX_FILES = 300
MAX_HISTORY_FILES = 50
MAX_LINKED_COMMITS = 20
MAX_COMMIT_FILES = 20

Location = tuple[str, str, str]
Insight = dict[str, Any]


async def change_evidence(
    db: AsyncSession, scope: WorkspaceScope, wanted: Collection[Location], links: Iterable[Mapping[str, Any]]
) -> list[Insight]:
    links = [link for link in links if link.get("kind") == "revision_link"]
    pins = {_location(link) for link in links}
    indexed = await _indexed(db, scope, {*sorted(wanted)[:MAX_FILES], *pins})
    changed = sorted(set(sorted(wanted)[:MAX_FILES]) & indexed)
    checkouts = await _checkouts(db, scope)
    archives = {key: repo for key, repo in checkouts.items() if snapshot_revision(repo)}

    historical = sorted(row for row in wanted if row[0] in archives and row[1] != snapshot_revision(archives[row[0]]))
    records = {}
    if historical:
        # A path must still be readable in the published snapshot. Do not probe arbitrary host paths.
        heads = {(repo, snapshot_revision(archives[repo]), path) for repo, _, path in historical}
        visible = await _indexed(db, scope, heads)
        for location in historical[:MAX_HISTORY_FILES]:
            repo, _, path = location
            head = repo, snapshot_revision(archives[repo]), path
            if head in visible:
                records[location] = await _commits(archives, head) or []
    insights = historical_insights(records, await historical_index(scope, archives, records))
    insights += await _file_history(checkouts, changed)
    linked, exact = await _linked_changes(db, scope, archives, links, set(changed))
    insights += linked
    # The text of a linked file is only known to be the changed text when the link names the indexed revision.
    texts = await _texts(db, scope, {*changed, *(location for location, same in exact.items() if same)})
    for location in [*changed, *sorted(set(exact) - set(changed))]:
        details = suggested_checks(location, texts.get(location), pinned=location in pins)
        checks = {row["code"] for row in details}
        insights = [row for row in insights if not (
            row["kind"] == "check" and _location(row) == location and row["code"] in checks
        )]
        insights += details
    insights += _pins_to_review(links, set(changed), indexed)
    return list({json.dumps(row, sort_keys=True): row for row in insights}.values())


def _location(link: Mapping[str, Any]) -> Location:
    return str(link.get("repository")), str(link.get("revision")), str(link.get("path"))


async def _indexed(db: AsyncSession, scope: WorkspaceScope, locations: Iterable[Location]) -> set[Location]:
    published = {(graph.repository_id, graph.revision): graph for graph in scope.published}
    paths: dict[tuple[str, str], set[str]] = defaultdict(set)
    for repository, revision, path in locations:
        if (repository, revision) in published:
            paths[repository, revision].add(path)
    found = set()
    node = CodeGraphNode
    for key, names in paths.items():
        statement = scoped_rows(select(node.path).distinct(), node, scope, [published[key]]).where(
            node.node_type == "file", node.is_stale.is_(False), node.path.in_(sorted(names))
        )
        found |= {(*key, path) for path in await db.scalars(statement)}
    return found


async def _checkouts(db: AsyncSession, scope: WorkspaceScope) -> dict[str, CodeRepository]:
    revisions = {graph.repository_id: graph.revision for graph in scope.published}
    repo = CodeRepository
    rows = await db.scalars(
        select(repo).where(
            repo.project_id == scope.workspace_id, repo.id.in_(sorted(revisions)), repo.is_active.is_(True)
        )
    )
    return {
        row.id: row
        for row in rows
        if can_read_repository(row)
        and (row.provider != "knowledge_snapshot" or snapshot_revision(row) == revisions[row.id])
        and managed_checkout(row) is not None
    }


async def _file_history(archives: Mapping[str, CodeRepository], changed: list[Location]) -> list[Insight]:
    insights: list[Insight] = []
    unavailable: list[Location] = []
    for location in changed[:MAX_HISTORY_FILES]:
        commits = await _commits(archives, location)
        if commits is None:
            unavailable.append(location)
        else:
            insights += history_insights(location, commits, refuse=_refuse)
            # A truncated text read can miss DDL. Reuse only facts from a byte-identical first-parent blob.
            for row in commits:
                if row.get("basis") == "first_parent" and row.get("same_content") is True:
                    insights.extend(_insight("check", location, code) for code in row["checks"] if code in CHECK_CODES)
                    break
    insights += _gaps(unavailable, "history_unavailable")
    insights += _gaps(changed[MAX_HISTORY_FILES:], "history_limit")
    return insights


async def _commits(archives: Mapping[str, CodeRepository], location: Location) -> list[dict] | None:
    repository, revision, path = location
    if repository not in archives:
        return None
    repo = archives[repository]
    if repo.provider != "knowledge_snapshot":
        root = managed_checkout(repo)
        if root is None or root.is_symlink() or not (root / ".git").is_dir() or (root / ".git").is_symlink():
            return None
        result = await asyncio.to_thread(history_anchors, root, revision, {"path": path})
        return result["commits"] or None
    history = await asyncio.to_thread(snapshot_history, repo, revision, path)
    if "snapshot_history_unavailable" in history["warnings"]:
        return None
    # Lineage goes first, because only it holds merge commits and an insight keeps just the first few commits.
    # It has no subject, so a commit that the file history also holds keeps the details recorded there.
    commits = history["commits"]
    known = {row["commit"]: row for row in commits}
    lineage = []
    for row in history.get("lineage", []):
        recorded = known.get(row["commit"], {})
        references = row.get("references") or recorded.get("references", [])
        lineage.append({**recorded, **row, "references": references})
    return [*lineage, *commits]


async def _linked_changes(
    db: AsyncSession,
    scope: WorkspaceScope,
    archives: Mapping[str, CodeRepository],
    links: list[Mapping[str, Any]],
    changed: set[Location],
) -> tuple[list[Insight], dict[Location, bool]]:
    insights: list[Insight] = []
    exact: dict[Location, bool] = {}
    usable = [
        link
        for link in links
        if _location(link) in changed and link.get("commit") and link.get("related_repository") in archives
    ]
    for link in usable[:MAX_LINKED_COMMITS]:
        repo, commit = archives[link["related_repository"]], link["commit"]
        revision = snapshot_revision(repo) or ""
        if link.get("related_path"):
            paths = [link["related_path"]]
        else:
            paths = await asyncio.to_thread(_paths_of_commit, repo.id, revision, commit)
        locations = sorted(await _indexed(db, scope, {(repo.id, revision, path) for path in paths}))
        origin = {"related_repository": link["repository"], "related_path": link["path"]}
        for location in locations[:MAX_COMMIT_FILES]:
            commits = [row for row in await _commits(archives, location) or [] if row.get("commit") == commit]
            if commits:
                insights += [{**row, **origin} for row in history_insights(location, commits, refuse=_refuse)]
                exact[location] = exact.get(location, False) or commit == revision
        if omitted := locations[MAX_COMMIT_FILES:]:
            insights.append({**_gap(omitted, "history_limit"), **origin, "commit": commit})
    insights += _gaps([_location(link) for link in usable[MAX_LINKED_COMMITS:]], "linked_history_limit")
    return insights, exact


def _paths_of_commit(repository_id: str, revision: str, commit: str) -> list[str]:
    index = repository_storage_dir(repository_id) / f"history-{revision}.json"
    try:
        data = load_history_index(index)
        if data["revision"] != revision:
            return []
        return [
            path
            for path, entry in data["files"].items()
            if any(row["commit"] == commit for row in [*entry["history"]["commits"], *entry["history"].get("lineage", [])])
        ]
    except (OSError, AttributeError, KeyError, TypeError, ValueError):
        return []


async def _texts(db: AsyncSession, scope: WorkspaceScope, locations: Iterable[Location]) -> dict[Location, str]:
    paths: dict[tuple[str, str], list[str]] = defaultdict(list)
    for repository, revision, path in sorted(locations):
        if needs_text(path):
            paths[repository, revision].append(path)
    texts = {}
    for graph in scope.published:
        key = (graph.repository_id, graph.revision or "")
        if key in paths:
            found = await load_verified_sources(db, scope, graph, paths[key])
            texts.update({(*key, path): text for path, text in found.items()})
    return texts


def _pins_to_review(links: list[Mapping[str, Any]], changed: set[Location], indexed: set[Location]) -> list[Insight]:
    files = {(repository, path) for repository, _, path in changed}
    repositories = {repository for repository, _ in files}
    rows = []
    for link in links:
        location, related, path = _location(link), link.get("related_repository"), link.get("related_path")
        if location in changed or location not in indexed or related not in repositories:
            continue
        if path and (related, path) not in files:
            continue
        origin = {"related_repository": related, **({"related_path": path} if path else {})}
        rows.append({**_insight("check", location, "deployment_pin"), **origin})
    return rows


def _refuse(subject: str) -> bool:
    return contains_secret(subject) or redact_secret_text(subject) != subject


def _gaps(locations: Iterable[Location], code: str) -> list[Insight]:
    groups: dict[str, list[Location]] = defaultdict(list)
    for location in locations:
        groups[location[0]].append(location)
    return [_gap(group, code) for group in groups.values()]


def _gap(locations: list[Location], code: str) -> Insight:
    return {**_insight("history", locations[0], code), "count": len(locations)}


def _insight(kind: str, location: Location, code: str) -> Insight:
    repository, revision, path = location
    return {"kind": kind, "repository": repository, "path": path, "revision": revision, "code": code}


__all__ = ["change_evidence"]
