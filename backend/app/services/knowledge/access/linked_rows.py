"""A merged graph row requires access to every linked source because their text cannot be separated.
Rows without links are governed by their Workspace."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import User
from ....models.project.knowledge_bindings import KnowledgeWorkspaceBinding
from ....models.project.knowledge_evidence import KnowledgeRevisionScope
from ..ledger.citations import resolve_citations
from ..ledger.current_reads import Revision, Source, current_revisions
from ..ledger.errors import EvidenceLedgerContractError, WorkspaceNotAccessibleError
from .authorization import AuthorizedWorkspace, authorize_workspace
from .bindings import resolve_scope
from .linked_sources import SourceNames, always_links_a_source, is_evidence_key, named_sources

_CHUNK = 400
# One Workspace this reader may use, and the products a binding limits it to (empty: all).
_Reader = tuple[AuthorizedWorkspace, tuple[str, ...]]


def _refs(row: Any) -> frozenset[str]:
    stored = row.source_refs if hasattr(row, "source_refs") else [row.source_ref]
    return frozenset(ref for ref in stored or () if isinstance(ref, str) and ref)


def _admitted(products: Iterable[str] | None, bound: tuple[str, ...]) -> bool:
    return not bound or bool(set(products or ()) & set(bound))


class LinkedRowReader:

    def __init__(self, db: AsyncSession, user: User, project_ids: Iterable[str] | None) -> None:
        self._db = db
        self._user = user
        self._scope = None if project_ids is None else frozenset(project_ids)
        self._denied: dict[tuple[str, str], bool] = {}
        self._authorized: dict[str, AuthorizedWorkspace | None] = {}
        self._bound: dict[str, tuple[list[_Reader], frozenset[str]]] = {}

    async def __call__(self, rows: Sequence[Any]) -> list[Any]:
        in_scope = [
            row for row in rows if not row.project_id or self._scope is None or row.project_id in self._scope
        ]
        wanted: dict[str, set[str]] = defaultdict(set)
        for row in in_scope:
            project_id = row.project_id or ""
            wanted[project_id].update(ref for ref in _refs(row) if (project_id, ref) not in self._denied)
        for project_id, refs in wanted.items():
            if refs:
                denied = await self._denied_refs(project_id, refs)
                self._denied.update({(project_id, ref): ref in denied for ref in refs})
        return [row for row in in_scope if not any(self._denied[row.project_id or "", ref] for ref in _refs(row))]

    async def _denied_refs(self, project_id: str, refs: set[str]) -> set[str]:
        if project_id:
            readers, projects = await self._bound_readers(project_id)
            names = await named_sources(self._db, refs, projects)
        else:
            # A row of no Workspace is read with the reader's own right in the Workspace that owns the source.
            names = await named_sources(self._db, refs, None)
            owners = sorted({owner for pairs in names.values() for owner, _ in pairs})
            readers = [(found, ()) for owner in owners if (found := await self._authorize(owner)) is not None]
        linked = {ref for ref in refs if always_links_a_source(ref) or ref in names}
        readable: set[str] = set()
        for reader in readers:
            if linked - readable:
                readable |= await self._readable(reader, linked - readable, names)
        return linked - readable

    async def _authorize(self, project_id: str) -> AuthorizedWorkspace | None:
        if project_id not in self._authorized:
            try:
                found = await authorize_workspace(self._db, current_user=self._user, workspace_id=project_id)
            except WorkspaceNotAccessibleError:
                found = None
            self._authorized[project_id] = found
        return self._authorized[project_id]

    async def _bound_readers(self, project_id: str) -> tuple[list[_Reader], frozenset[str]]:
        if project_id not in self._bound:
            readers: list[_Reader] = []
            authorized = await self._authorize(project_id)
            if authorized is not None:
                scope = await resolve_scope(self._db, authorized)
                readers = [(authorized, ()), *((source.authorized, source.products) for source in scope.sources)]
            # Revoked bindings count too: a label from a former library must stay recognizable as a link.
            binding = KnowledgeWorkspaceBinding
            sources = await self._db.scalars(
                select(binding.source_project_id).where(binding.reader_project_id == project_id)
            )
            self._bound[project_id] = (readers, frozenset({project_id, *sources}))
        return self._bound[project_id]

    async def _readable(self, reader: _Reader, refs: set[str], names: SourceNames) -> set[str]:
        authorized, products = reader
        owned = {
            ref: {key for owner, key in names.get(ref, ()) if owner == authorized.project_id}
            for ref in refs
            if not is_evidence_key(ref)
        }
        current = await self._current_sources(authorized, products, {key for keys in owned.values() for key in keys})
        readable = {ref for ref, keys in owned.items() if keys and keys <= current}
        evidence = sorted(ref for ref in refs if is_evidence_key(ref) and ref in names)
        for start in range(0, len(evidence), _CHUNK):
            try:
                resolved = await resolve_citations(
                    self._db, authorized.project_id, tuple(evidence[start : start + _CHUNK]),
                    principal_keys=authorized.principal_keys,
                )
            except EvidenceLedgerContractError:
                continue  # An inconsistent ledger record proves no permission: its rows stay denied.
            readable.update(key for key, citation in resolved.items() if _admitted(citation.products, products))
        return readable

    async def _current_sources(
        self, authorized: AuthorizedWorkspace, products: tuple[str, ...], source_keys: set[str]
    ) -> set[str]:
        found: set[str] = set()
        ordered = sorted(source_keys)
        for start in range(0, len(ordered), _CHUNK):
            statement = (
                current_revisions(authorized.project_id, authorized.principal_keys)
                .outerjoin(
                    KnowledgeRevisionScope,
                    (KnowledgeRevisionScope.revision_id == Revision.id)
                    & (KnowledgeRevisionScope.project_id == authorized.project_id),
                )
                .where(Source.source_key.in_(ordered[start : start + _CHUNK]))
                .with_only_columns(Source.source_key, KnowledgeRevisionScope.products, maintain_column_froms=True)
            )
            for source_key, source_products in (await self._db.execute(statement)).all():
                if _admitted(source_products, products):
                    found.add(source_key)
        return found


__all__ = ["LinkedRowReader"]
