"""Re-extract explicit references from current, readable passages on demand."""

import re
from collections import defaultdict

from sqlalchemy import select

from ....models.project.knowledge_graph import KnowledgeGraphNode
from ....models.runtime.code_intelligence import CodeRepository
from ..ingestion.spans import derive_evidence_key
from .citations import resolve_citations
from .code_origin import origin_of, with_code_origin
from .current_reads import Revision, Span, current_revisions, readable_spans

# Only a literal mention is recoverable. Do not infer causation, ownership or dependencies.
_LITERAL = {"references", "mentions"}


def _refers_to(title, source, target):
    return (
        3 <= len(target) <= 300
        and source
        and source.casefold() != target.casefold()
        and (title == source or title.startswith(source + ":"))
    )


async def _names(db, auth, pending):
    ids = {key for edge in pending for key in (edge.source_node_id, edge.target_node_id)}
    node = KnowledgeGraphNode
    return dict(
        (
            await db.execute(
                select(node.id, node.display_name).where(
                    node.project_id == auth.project_id, node.id.in_(ids), node.status == "active"
                )
            )
        ).all()
    )


async def recover_references(db, auth, edges, links):
    pending = [edge for edge in edges if edge.edge_type in _LITERAL and edge.project_id == auth.project_id]
    if not pending:
        return {}
    names = await _names(db, auth, pending)
    wanted = defaultdict(dict)
    for edge in pending:
        source = names.get(edge.source_node_id) or ""
        target = names.get(edge.target_node_id) or ""
        for ref in edge.source_refs or ():
            link = links.get(ref) if isinstance(ref, str) else None
            if not link or link.get("scope") != "source_only" or not _refers_to(link["source_title"], source, target):
                continue
            wanted[link["revision_id"]][edge.id, ref] = re.compile(r"(?<![\w-])" + re.escape(target) + r"(?![\w-])")
    if not wanted:
        return {}
    stmt = (
        readable_spans(auth.project_id, auth.principal_keys)
        .where(Span.revision_id.in_(wanted))
        .order_by(Span.revision_id, Span.span_ordinal)
        .execution_options(yield_per=200)
    )
    keys = {}
    async_result = await db.stream(stmt)
    async for row in async_result:
        remaining = wanted[row.revision_id]
        for pair, pattern in tuple(remaining.items()):
            if pattern.search(row.text):
                keys[pair] = derive_evidence_key(row.revision_id, row.span_ordinal)
                del remaining[pair]
    resolved = await resolve_citations(
        db, auth.project_id, tuple(set(keys.values())), principal_keys=auth.principal_keys
    )
    return {pair: resolved[key] for pair, key in keys.items() if key in resolved}


def _contains_path(parent, child, repository, path):
    root = repository.rstrip("/").rsplit("/", 1)[-1]
    if not root or not parent or not child or any(part in ("", ".", "..") for part in path.split("/")):
        return False
    return child == f"{root}/{path}" and child.startswith(parent + "/")


async def recover_paths(db, auth, edges, links):
    pending = [edge for edge in edges if edge.edge_type == "contains" and edge.project_id == auth.project_id]
    if not pending:
        return {}
    names = await _names(db, auth, pending)
    revisions = {link["revision_id"] for link in links.values() if link.get("scope") == "source_only"}
    stmt = with_code_origin(current_revisions(auth.project_id, auth.principal_keys), auth.project_id)
    stmt = stmt.add_columns(CodeRepository.name).where(Revision.id.in_(revisions), CodeRepository.id.is_not(None))
    files = defaultdict(list)
    for row in await db.execute(stmt):
        files[row.id].append(row)
    proofs = {}
    for edge in pending:
        for ref in edge.source_refs or ():
            link = links.get(ref) if isinstance(ref, str) else None
            if not link or link.get("scope") != "source_only":
                continue
            matches = files[link["revision_id"]]
            if len(matches) != 1:
                continue
            row = matches[0]
            if _contains_path(names.get(edge.source_node_id), names.get(edge.target_node_id), row.name, row.path):
                proofs[edge.id, ref] = {**link, "scope": "repository_path", "repository": origin_of(row)}
    return proofs
