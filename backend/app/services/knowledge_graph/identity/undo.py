"""Restore linked identities and detach facts attributed to the wrong node."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import KnowledgeGraphAlias, KnowledgeGraphEdge, KnowledgeGraphNode, KnowledgeMergeProposal
from ....time_utils import utc_now
from .links import (
    HISTORY_KEY,
    LINK_KEY,
    LINKS_KEY,
    STATUS_ACTIVE,
    STATUS_MERGED,
    EdgeKey,
    IdentityLinkError,
    add_refs,
    claims_of,
    current_node,
    edge_from_snapshot,
    edge_key,
    edges_of,
    read_provenance,
    set_separation,
    touching_sides,
    trust_without_link,
    write_provenance,
)


@dataclass
class _Undo:
    db: AsyncSession
    keep: KnowledgeGraphNode
    merged: KnowledgeGraphNode
    journal: dict[str, Any]
    merged_refs: set[str]
    kept_refs: set[str]
    linked_at: datetime
    # Relations the merged node has again, by their unique key.
    restored: dict[EdgeKey, KnowledgeGraphEdge] = field(default_factory=dict)
    # Sources whose relations could not be assigned to one identity: ingesting them again rebuilds those relations.
    reingest: set[str] = field(default_factory=set)
    counts: dict[str, int] = field(
        default_factory=lambda: {
            "restored_aliases": 0, "restored_edges": 0, "restored_claims": 0,
            "reassigned_derived": 0, "removed_derived": 0,
        }
    )

    @property
    def exclusive_refs(self) -> set[str]:
        return self.merged_refs - self.kept_refs

    def derived_after_link(self, row: Any) -> bool:
        return row.created_at is not None and row.created_at >= self.linked_at


def _set_refs(row: Any, refs: set[str], trust_before: str) -> None:
    row.source_refs = sorted(refs)
    row.trust_level = trust_without_link(row.trust_level, trust_before, refs)


async def _give_to_merged(undo: _Undo, edge: KnowledgeGraphEdge, sides: list[str]) -> None:
    source = undo.merged.id if "source" in sides else edge.source_node_id
    target = undo.merged.id if "target" in sides else edge.target_node_id
    key = edge_key(edge, source, target)
    twin = undo.restored.get(key)
    if twin is not None and twin.id != edge.id:
        add_refs(twin, edge.source_refs or [])
        await undo.db.delete(edge)
        return
    edge.source_node_id, edge.target_node_id = source, target
    undo.restored[key] = edge


async def _restore_moved_edges(undo: _Undo, on_keep: dict[str, KnowledgeGraphEdge]) -> None:
    for entry in undo.journal["edges"]:
        edge = on_keep.get(entry["id"])
        if edge is None or any(getattr(edge, f"{side}_node_id") != undo.keep.id for side in entry["sides"]):
            continue
        original = set(entry["refs"])
        gained = set(edge.source_refs or []) - original
        # Evidence the kept identity added to this relation cannot stay here: its source has to be read again.
        undo.reingest |= gained - undo.exclusive_refs
        _set_refs(edge, original | (gained & undo.merged_refs), entry["trust"])
        await _give_to_merged(undo, edge, entry["sides"])
        undo.counts["restored_edges"] += 1


async def _restore_removed_edges(undo: _Undo, on_keep: dict[str, KnowledgeGraphEdge]) -> None:
    for entry in undo.journal["removed_edges"]:
        survivor = on_keep.get(entry["survivor_id"] or "")
        if survivor is not None:
            refs = set(survivor.source_refs or []) - (set(entry["added_refs"]) - undo.kept_refs)
            _set_refs(survivor, refs, entry["survivor_trust"])
        edge = edge_from_snapshot(entry["row"])
        endpoints = {}
        for side in ("source", "target"):
            node_id = getattr(edge, f"{side}_node_id")
            if node_id != undo.merged.id:
                other = await current_node(undo.db, await undo.db.get(KnowledgeGraphNode, node_id))
                node_id = other.id if other is not None else None
            endpoints[side] = node_id
        if not all(endpoints.values()) or await undo.db.get(KnowledgeGraphEdge, edge.id) is not None:
            continue
        edge.source_node_id, edge.target_node_id = endpoints["source"], endpoints["target"]
        twin = undo.restored.get(edge_key(edge))
        if twin is not None:
            add_refs(twin, edge.source_refs or [])
            continue
        undo.db.add(edge)
        undo.restored[edge_key(edge)] = edge
        undo.counts["restored_edges"] += 1


async def _correct_derived_edges(undo: _Undo, on_keep: dict[str, KnowledgeGraphEdge]) -> None:
    journaled = {entry["id"] for entry in undo.journal["edges"]}
    for edge in on_keep.values():
        refs = set(edge.source_refs or [])
        wrong = refs & undo.merged_refs
        if edge.id in journaled or not wrong:
            continue
        derived = undo.derived_after_link(edge)
        if derived and refs <= undo.exclusive_refs:
            await _give_to_merged(undo, edge, touching_sides(edge, undo.keep.id, ("source", "target")))
            undo.counts["reassigned_derived"] += 1
        elif refs - wrong:
            edge.source_refs = sorted(refs - wrong)
            undo.reingest |= wrong
        elif derived:
            await undo.db.delete(edge)
            undo.reingest |= refs
            undo.counts["removed_derived"] += 1


async def _restore_claims(undo: _Undo) -> None:
    sides_by_id = {entry["id"]: entry["sides"] for entry in undo.journal["claims"]}
    for claim in await claims_of(undo.db, undo.keep.id):
        refs = set(claim.source_refs or [])
        if claim.id in sides_by_id:
            for side in sides_by_id[claim.id]:
                setattr(claim, f"{side}_node_id", undo.merged.id)
            undo.counts["restored_claims"] += 1
        elif not refs or not refs <= undo.merged_refs or not undo.derived_after_link(claim):
            continue
        elif refs <= undo.exclusive_refs:
            for side in touching_sides(claim, undo.keep.id, ("subject", "object")):
                setattr(claim, f"{side}_node_id", undo.merged.id)
            undo.counts["reassigned_derived"] += 1
        else:
            claim.status = "retracted"
            undo.reingest |= refs
            undo.counts["removed_derived"] += 1


async def _restore_aliases(undo: _Undo) -> None:
    rows = await undo.db.execute(
        select(KnowledgeGraphAlias).where(
            KnowledgeGraphAlias.node_id == undo.keep.id,
            KnowledgeGraphAlias.normalized_alias.in_(undo.journal["aliases"]),
        )
    )
    for alias in rows.scalars().all():
        alias.node_id = undo.merged.id
        undo.counts["restored_aliases"] += 1


def _restore_nodes(undo: _Undo) -> None:
    keep, merged, before = undo.keep, undo.merged, undo.journal["keep_before"]
    own_refs = set(before["source_refs"]) | undo.kept_refs
    foreign_refs = (set(merged.source_refs or []) | undo.merged_refs) - own_refs
    _set_refs(keep, set(keep.source_refs or []) - foreign_refs, before["trust_level"])
    add_refs(merged, undo.merged_refs)
    added = before["added_properties"]
    keep.properties = {
        key: value for key, value in (keep.properties or {}).items() if key not in added or added[key] != value
    }
    if keep.description == merged.description:
        keep.description = before["description"]
    if keep.display_name == merged.display_name:
        keep.display_name = before["display_name"]
    merged.properties = {key: value for key, value in (merged.properties or {}).items() if key != "merged_into"}
    merged.status = STATUS_ACTIVE


async def _record_correction(undo: _Undo, decided_by: str | None, reason: str) -> None:
    keep, merged, journal = undo.keep, undo.merged, undo.journal
    entry = {key: journal[key] for key in ("keep_node_id", "origin", "evidence", "decided_by", "linked_at")}
    entry |= {"undone_at": utc_now().isoformat(), "undone_by": decided_by, "undo_reason": reason}
    write_provenance(merged, HISTORY_KEY, [*read_provenance(merged, HISTORY_KEY, []), entry])
    write_provenance(merged, LINK_KEY, None)
    write_provenance(keep, LINKS_KEY, [item for item in read_provenance(keep, LINKS_KEY, []) if item != merged.id])
    # Without this the next ingestion of the same evidence would repeat the corrected link.
    set_separation(keep, merged, separated=True)
    pair = [keep.id, merged.id]
    proposals = await undo.db.execute(
        select(KnowledgeMergeProposal).where(
            KnowledgeMergeProposal.keep_node_id.in_(pair),
            KnowledgeMergeProposal.merge_node_id.in_(pair),
            KnowledgeMergeProposal.status == "merged",
        )
    )
    for proposal in proposals.scalars().all():
        proposal.status = "reverted"


async def _load(db: AsyncSession, merged_node_id: str, project_id: str | None) -> _Undo:
    merged = await db.get(KnowledgeGraphNode, merged_node_id)
    if merged is None or merged.project_id != project_id:
        raise IdentityLinkError(f"Unknown identity link '{merged_node_id}'")
    journal = read_provenance(merged, LINK_KEY)
    if merged.status != STATUS_MERGED or not journal:
        raise IdentityLinkError("The node has no identity link that can be undone")
    keep = await db.get(KnowledgeGraphNode, journal["keep_node_id"])
    if keep is None or keep.status != STATUS_ACTIVE:
        raise IdentityLinkError("The kept node was linked further; undo that link first")
    return _Undo(
        db=db, keep=keep, merged=merged, journal=journal,
        merged_refs=set(journal["attributed"]["merged"]), kept_refs=set(journal["attributed"]["kept"]),
        linked_at=datetime.fromisoformat(journal["linked_at"]),
    )


async def undo_identity_link(
    db: AsyncSession,
    *,
    merged_node_id: str,
    project_id: str | None,
    decided_by: str | None = None,
    reason: str = "",
) -> dict[str, Any]:
    """Restore the merged node and take its relations back from the kept one. ``project_id`` is the Workspace the
    caller is authorized for (``None``: instance-global nodes); a node outside it is reported as unknown."""
    undo = await _load(db, merged_node_id, project_id)
    await db.flush()
    on_keep = {edge.id: edge for edge in await edges_of(db, undo.keep.id)}
    undo.restored = {edge_key(edge): edge for edge in await edges_of(db, undo.merged.id)}
    await _restore_moved_edges(undo, on_keep)
    await _restore_removed_edges(undo, on_keep)
    await _correct_derived_edges(undo, on_keep)
    await _restore_claims(undo)
    await _restore_aliases(undo)
    _restore_nodes(undo)
    await _record_correction(undo, decided_by, reason)
    await db.flush()
    return {
        "kept": undo.keep.id, "restored": undo.merged.id, **undo.counts,
        "reingest_source_refs": sorted(undo.reingest),
    }
