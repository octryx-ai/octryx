"""Applying an identity link: re-point aliases, edges and claims, retire the merged node, journal every change."""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import KnowledgeGraphAlias, KnowledgeGraphNode, KnowledgeMergeProposal
from ....time_utils import utc_now
from .links import (
    LINK_KEY,
    LINKS_KEY,
    ORIGIN_AUTOMATIC,
    ORIGIN_REVIEWED,
    STATUS_ACTIVE,
    STATUS_MERGED,
    IdentityLinkError,
    add_refs,
    are_separated,
    claims_of,
    edge_key,
    edges_of,
    read_provenance,
    set_separation,
    snapshot_edge,
    touching_sides,
    write_provenance,
)


async def _move_aliases(db: AsyncSession, keep: KnowledgeGraphNode, merge: KnowledgeGraphNode) -> list[str]:
    moved = []
    rows = await db.execute(select(KnowledgeGraphAlias).where(KnowledgeGraphAlias.node_id == merge.id))
    # Both nodes are in one Workspace, where a normalized alias is unique: nothing can collide.
    for alias in rows.scalars().all():
        alias.node_id = keep.id
        moved.append(alias.normalized_alias)
    return sorted(moved)


async def _move_edges(
    db: AsyncSession, keep: KnowledgeGraphNode, merge: KnowledgeGraphNode
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    moved: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    taken = {edge_key(edge): edge for edge in await edges_of(db, keep.id)}
    for edge in await edges_of(db, merge.id):
        sides = touching_sides(edge, merge.id, ("source", "target"))
        source = keep.id if "source" in sides else edge.source_node_id
        target = keep.id if "target" in sides else edge.target_node_id
        key = edge_key(edge, source, target)
        survivor = taken.get(key)
        if source == target or survivor is not None:
            # A self-loop, or a relation the kept node already has: the row goes, its snapshot stays in the journal.
            removed.append(
                {
                    "row": snapshot_edge(edge),
                    "survivor_id": survivor.id if survivor is not None else None,
                    "survivor_trust": survivor.trust_level if survivor is not None else None,
                    "added_refs": add_refs(survivor, edge.source_refs or []) if survivor is not None else [],
                }
            )
            await db.delete(edge)
            continue
        moved.append(
            {"id": edge.id, "sides": sides, "refs": list(edge.source_refs or []), "trust": edge.trust_level}
        )
        edge.source_node_id, edge.target_node_id = source, target
        taken[key] = edge
    return moved, removed


async def _move_claims(
    db: AsyncSession, keep: KnowledgeGraphNode, merge: KnowledgeGraphNode
) -> list[dict[str, Any]]:
    moved = []
    for claim in await claims_of(db, merge.id):
        sides = touching_sides(claim, merge.id, ("subject", "object"))
        for side in sides:
            setattr(claim, f"{side}_node_id", keep.id)
        moved.append({"id": claim.id, "sides": sides})
    return moved


def _combine_nodes(keep: KnowledgeGraphNode, merge: KnowledgeGraphNode) -> dict[str, Any]:
    kept_properties = keep.properties or {}
    before = {
        "display_name": keep.display_name,
        "description": keep.description or "",
        "trust_level": keep.trust_level,
        "source_refs": list(keep.source_refs or []),
        "added_properties": {
            key: value for key, value in (merge.properties or {}).items() if key not in kept_properties
        },
    }
    keep.properties = {**(merge.properties or {}), **kept_properties}
    add_refs(keep, merge.source_refs or [])
    if not keep.description and merge.description:
        keep.description = merge.description
    return before


async def _linkable_nodes(
    db: AsyncSession, keep_node_id: str, merge_node_id: str, origin: str
) -> tuple[KnowledgeGraphNode, KnowledgeGraphNode]:
    keep = await db.get(KnowledgeGraphNode, keep_node_id)
    merge = await db.get(KnowledgeGraphNode, merge_node_id)
    if keep is None or merge is None or keep.id == merge.id:
        raise IdentityLinkError("merge_nodes requires two distinct existing nodes")
    if keep.project_id != merge.project_id:
        raise IdentityLinkError("Nodes of different Workspaces cannot be linked")
    if origin == ORIGIN_AUTOMATIC and keep.node_type != merge.node_type:
        raise IdentityLinkError("Nodes of different types cannot be linked")
    if keep.status != STATUS_ACTIVE or merge.status != STATUS_ACTIVE:
        raise IdentityLinkError("Only two active nodes can be linked")
    if origin == ORIGIN_AUTOMATIC and are_separated(keep, merge):
        raise IdentityLinkError("A correction keeps these nodes separate; only a review can link them again")
    return keep, merge


async def merge_nodes(
    db: AsyncSession,
    *,
    keep_node_id: str,
    merge_node_id: str,
    origin: str = ORIGIN_REVIEWED,
    evidence: dict[str, Any] | None = None,
    decided_by: str | None = None,
) -> dict[str, Any]:
    """Link ``merge_node_id`` into the kept node and retire it (status='merged')."""
    if origin not in (ORIGIN_AUTOMATIC, ORIGIN_REVIEWED):
        raise IdentityLinkError(f"Unknown identity link origin '{origin}'")
    keep, merge = await _linkable_nodes(db, keep_node_id, merge_node_id, origin)
    await db.flush()

    aliases = await _move_aliases(db, keep, merge)
    edges, removed_edges = await _move_edges(db, keep, merge)
    claims = await _move_claims(db, keep, merge)
    journal = {
        "keep_node_id": keep.id,
        "origin": origin,
        "evidence": dict(evidence or {}),
        "decided_by": decided_by,
        "linked_at": utc_now().isoformat(),
        "aliases": aliases,
        "edges": edges,
        "removed_edges": removed_edges,
        "claims": claims,
        "keep_before": _combine_nodes(keep, merge),
        "attributed": {"kept": [], "merged": []},
    }
    if origin == ORIGIN_REVIEWED:
        set_separation(keep, merge, separated=False)
    write_provenance(merge, LINK_KEY, journal)
    write_provenance(keep, LINKS_KEY, sorted({*read_provenance(keep, LINKS_KEY, []), merge.id}))
    merge.status = STATUS_MERGED
    merge.properties = {**(merge.properties or {}), "merged_into": keep.id}

    await db.flush()
    return {
        "kept": keep.id,
        "merged": merge.id,
        "moved_aliases": len(aliases),
        "moved_edges": len(edges),
        "moved_claims": len(claims),
    }


async def propose_identity_review(
    db: AsyncSession,
    *,
    keep: KnowledgeGraphNode,
    merge: KnowledgeGraphNode,
    signal: str,
    confidence: float,
    reason: str,
) -> KnowledgeMergeProposal | None:
    """Record weak identity evidence for a human. A pair that already has a proposal or a correction gets none."""
    if keep.id == merge.id or keep.project_id != merge.project_id or are_separated(keep, merge):
        return None
    pair = [keep.id, merge.id]
    known = await db.execute(
        select(KnowledgeMergeProposal.id).where(
            KnowledgeMergeProposal.keep_node_id.in_(pair), KnowledgeMergeProposal.merge_node_id.in_(pair)
        )
    )
    if known.first() is not None:
        return None
    proposal = KnowledgeMergeProposal(
        project_id=keep.project_id, keep_node_id=keep.id, merge_node_id=merge.id,
        signal=signal, confidence=confidence, reason=reason, status="needs_review",
    )
    db.add(proposal)
    await db.flush()
    return proposal


async def _require_proposal_scope(db: AsyncSession, proposal: KnowledgeMergeProposal) -> None:
    if proposal.project_id is None:
        return
    outside = await db.execute(
        select(KnowledgeGraphNode.id).where(
            KnowledgeGraphNode.id.in_([proposal.keep_node_id, proposal.merge_node_id]),
            or_(KnowledgeGraphNode.project_id.is_(None), KnowledgeGraphNode.project_id != proposal.project_id),
        )
    )
    if outside.first() is not None:
        raise IdentityLinkError("A Workspace proposal cannot link nodes outside its Workspace")


async def decide_merge_proposal(
    db: AsyncSession,
    *,
    proposal_id: str,
    approve: bool,
    decided_by: str | None = None,
) -> dict[str, Any]:
    """Approve (apply) or reject a needs_review proposal — the governed gate."""
    proposal = await db.get(KnowledgeMergeProposal, proposal_id)
    if proposal is None:
        raise ValueError(f"Unknown merge proposal '{proposal_id}'")
    if proposal.status != "needs_review":
        return {"status": proposal.status, "proposal_id": proposal.id, "applied": False}

    result: dict[str, Any] = {}
    if approve:
        # A refused link raises before the proposal changes: it stays open.
        await _require_proposal_scope(db, proposal)
        result = await merge_nodes(
            db, keep_node_id=proposal.keep_node_id, merge_node_id=proposal.merge_node_id, origin=ORIGIN_REVIEWED,
            evidence={"signal": proposal.signal, "confidence": proposal.confidence, "proposal_id": proposal.id},
            decided_by=decided_by,
        )
    proposal.status = "merged" if approve else "rejected"
    proposal.decided_by = decided_by
    proposal.decided_at = utc_now()
    await db.flush()
    return {"status": proposal.status, "proposal_id": proposal.id, "applied": approve, **result}
