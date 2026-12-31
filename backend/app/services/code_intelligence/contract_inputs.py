"""Inputs for the HTTP contract resolver: scoped declarations, and evidence read from verified source text."""
# A declaration is untrusted. It selects places to look at and never supplies evidence.

from __future__ import annotations

import asyncio
import logging
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import islice
from typing import Any

from octryx_code_intelligence import Snapshot
from octryx_code_intelligence.contract_declarations import (
    DECLARATION_FIELDS,
    ContractDeclaration,
    read_declaration,
)
from octryx_code_intelligence.contract_evidence import EVIDENCE_FIELD
from octryx_code_intelligence.contracts import MAX_DECLARATIONS, attach_contract_evidence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphNode, WorkRepositoryProfile
from app.services.code_intelligence.contract_sources import load_verified_sources
from app.services.code_intelligence.workspace_scope import load_workspace_scope, scoped_rows

logger = logging.getLogger(__name__)

MAX_LOADED_DECLARATIONS = 1000
MAX_SOURCE_PATHS = 100
# A full commit id, or the id of one index run. A branch, a tag or a short id can name different source over time.
_EXACT_REVISION = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?|run:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# The codes are those of the contract resolver where it has one for the same reason.
_REFUSALS = {
    "invalid_declaration": "{count} declarations are malformed, name no exact revision or belong to another repository",
    "same_repository": "{count} declarations name one repository as consumer and provider",
    "snapshot_missing": "{count} declarations name a repository that is not available in this selection",
    "declaration_limit": "only the first {limit} declarations were read",
}


@dataclass(frozen=True)
class DeclaredContracts:
    # The usable declarations, and one warning per reason that others were left out.

    rows: list[dict[str, Any]]
    warnings: list[dict[str, Any]]


async def load_declarations(
    db: AsyncSession, *, workspace_id: str, repository_ids: Iterable[str]
) -> list[dict[str, Any]]:
    # Return only the usable declarations of ``load_declared_contracts``.
    declared = await load_declared_contracts(db, workspace_id=workspace_id, repository_ids=repository_ids)
    return declared.rows


async def load_declared_contracts(
    db: AsyncSession, *, workspace_id: str, repository_ids: Iterable[str]
) -> DeclaredContracts:
    # Return the contracts declared on active repository profiles of this Workspace.
    # Both sides must be readable repositories among ``repository_ids``, and the profile must belong to one of them.
    # A warning never names a repository, because a declaration can point outside the authorized selection.
    scope = await load_workspace_scope(db, workspace_id=workspace_id, repository_ids=repository_ids)
    readable = {graph.repository_id for graph in scope.graphs}
    if not readable:
        return DeclaredContracts([], [])
    profile = WorkRepositoryProfile
    rows = await db.execute(
        select(profile.id, profile.code_repository_id, profile.multi_repo_dependencies_json)
        .where(
            profile.project_id == scope.workspace_id,
            profile.code_repository_id.in_(sorted(readable)),
            profile.is_active.is_(True),
        )
        .order_by(profile.created_at, profile.id)
    )
    found: dict[ContractDeclaration, dict[str, Any]] = {}
    refused: Counter[str] = Counter()
    for profile_id, owner, stored in rows.all():
        rejected = 0
        for row in stored if isinstance(stored, list) else []:
            # The column also holds dependencies that are not HTTP contracts.
            if not isinstance(row, Mapping) or not {"consumer", "provider"} & row.keys():
                continue
            # Only the declaration fields are read, so a stored claim such as "verified" goes no further.
            fields = {key: row[key] for key in sorted(DECLARATION_FIELDS & row.keys())}
            contract = _read(fields)
            if contract is None or (refusal := _refusal(contract, owner, readable)):
                refused["invalid_declaration" if contract is None else refusal] += 1
                rejected += 1
            elif contract not in found and len(found) >= MAX_LOADED_DECLARATIONS:
                logger.warning("code_contracts.declaration_limit", extra={"workspace_id": scope.workspace_id})
                refused["declaration_limit"] += 1
                return DeclaredContracts(list(found.values()), _refusal_warnings(refused))
            else:
                found.setdefault(contract, fields)
        if rejected:
            logger.warning(
                "code_contracts.declarations_rejected", extra={"profile_id": profile_id, "rejected": rejected}
            )
    return DeclaredContracts(list(found.values()), _refusal_warnings(refused))


async def enrich_snapshot(
    db: AsyncSession,
    *,
    workspace_id: str,
    repository_id: str,
    snapshot: Snapshot,
    declarations: Iterable[Any],
) -> Snapshot:
    # Attach evidence at the declared paths of one published snapshot.
    # The snapshot is returned unchanged when it is not the published revision of a readable repository. Evidence that
    # the index run stored is kept. A path without verifiable source gets a warning and no evidence.
    declared = _declared_paths(declarations, snapshot) if snapshot.repository == repository_id else set()
    if not declared:
        return snapshot
    scope = await load_workspace_scope(db, workspace_id=workspace_id, repository_ids=[repository_id])
    graph = scope.find(repository_id)
    if graph is None or not graph.run_id or graph.revision != snapshot.revision:
        return snapshot
    open_paths = await asyncio.to_thread(_paths_without_evidence, snapshot, declared)
    if not open_paths:
        return snapshot
    selected = dict(sorted(open_paths.items())[:MAX_SOURCE_PATHS])
    complete = await _complete_paths(db, scope, graph, selected)
    sources = await load_verified_sources(db, scope, graph, complete)
    warnings = [f"contract source unavailable: {path}" for path in selected if path not in sources]
    if len(open_paths) > len(selected):
        warnings.append("contract source limit reached")
    return await asyncio.to_thread(_attach, snapshot, sources, warnings)


def _read(row: object) -> ContractDeclaration | None:
    try:
        return read_declaration(row)
    except ValueError:
        return None


def _refusal(contract: ContractDeclaration, owner: str, readable: set[str]) -> str | None:
    sides = (contract.consumer, contract.provider)
    repositories = {side.repository for side in sides}
    # Checked first and with one answer, so it does not tell whether an unreadable repository exists.
    if not repositories <= readable:
        return "snapshot_missing"
    if len(repositories) != 2:
        return "same_repository"
    if owner not in repositories or not all(_EXACT_REVISION.fullmatch(side.revision) for side in sides):
        return "invalid_declaration"
    return None


def _refusal_warnings(refused: Mapping[str, int]) -> list[dict[str, Any]]:
    return [
        {"code": code, "message": message.format(count=refused[code], limit=MAX_LOADED_DECLARATIONS)}
        for code, message in _REFUSALS.items()
        if refused.get(code)
    ]


def _declared_paths(declarations: Iterable[Any], snapshot: Snapshot) -> set[str]:
    contracts = (_read(row) for row in islice(declarations, MAX_DECLARATIONS))
    return {
        side.path
        for contract in contracts
        if contract is not None
        for side in (contract.consumer, contract.provider)
        if side.repository == snapshot.repository and side.revision == snapshot.revision
    }


def _paths_without_evidence(snapshot: Snapshot, declared: set[str]) -> dict[str, set[str]]:
    ids: dict[str, set[str]] = {}
    supplied = set()
    for node in snapshot.as_dict()["nodes"]:
        if node["path"] in declared:
            ids.setdefault(node["path"], set()).add(node["id"])
            if node.get(EVIDENCE_FIELD) is not None:
                supplied.add(node["path"])
    return {path: keys for path, keys in ids.items() if path not in supplied}


async def _complete_paths(db, scope, graph, loaded: Mapping[str, set[str]]) -> list[str]:
    # A missing inner declaration would hand its call to the declaration around it. Rows of another run may differ
    # from the text of this one. Both cases are left without evidence.
    node = CodeGraphNode
    statement = scoped_rows(select(node.path, node.id), node, scope, [graph]).where(
        node.path.in_(sorted(loaded)), node.is_stale.is_(False)
    )
    stored: dict[str, set[str]] = {}
    for path, node_id in (await db.execute(statement)).all():
        stored.setdefault(path, set()).add(node_id)
    return [path for path, keys in loaded.items() if stored.get(path) == keys]


def _attach(snapshot: Snapshot, sources: Mapping[str, str], warnings: list[str]) -> Snapshot:
    data = snapshot.as_dict()
    # The index run stores every route it could prove from the whole repository. A route read here was not proven
    # there, and these few files cannot show why: a mount in another file, or an incomplete scan.
    rows, notes = attach_contract_evidence(
        [node for node in data["nodes"] if node["path"] in sources], sources, all_sources=False
    )
    fresh = {row["id"]: row for row in rows}
    nodes = [fresh.get(node["id"], node) for node in data["nodes"]]
    return Snapshot(
        snapshot.repository, snapshot.revision, nodes, data["edges"], [*data["warnings"], *notes, *warnings]
    )


__all__ = [
    "MAX_LOADED_DECLARATIONS",
    "MAX_SOURCE_PATHS",
    "DeclaredContracts",
    "enrich_snapshot",
    "load_declarations",
    "load_declared_contracts",
]
