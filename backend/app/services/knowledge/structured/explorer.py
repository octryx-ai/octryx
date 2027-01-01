"""The structured layers in the Workspace graph explorer: a bounded, cited window."""

from __future__ import annotations

from itertools import zip_longest
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_structured import KnowledgeStructuredEdge, KnowledgeStructuredNode
from ..access.authorization import AuthorizedWorkspace
from .describe import describe
from .match_pages import MatchPage, match_page
from .overview import PER_TYPE, domain_seeds
from .profile_types import LAYERS
from .read import NodeView, cites_of, presented_citations, visible_edges, visible_nodes
from .tickets import ticket_types
from .workspace_profile import workspace_profile_id

MAX_CANDIDATES = 600
MAX_EDGES = 300
_OVERVIEW = {
    "manual": ("contains", "requires", "supports"),
    "configuration": ("configures", "inconsistent_across"),
    "operations": ("runs_in", "caused_by", "assigned_to_group", "uses_image", "affects_service"),
}
_SPINE_SOURCES = {"contains": ("Document",), "configures": ("ConfigFile",)}
_PROVENANCE = ("citation", "cite_as", "evidence_key", "source_title", "source_url", "section", "source_id",
               "revision_id", "page", "line", "repository")


def node_summary(node_type: str, props: dict[str, Any]) -> str:
    if node_type == "Parameter":
        parts = [f"default {props['default']}" if props.get("default") is not None else "",
                 props.get("unit") or "", props.get("description") or ""]
        return " ".join(part for part in parts if part)[:300]
    if node_type == "ConfiguredSetting":
        return f"{props.get('path')} line {props.get('line')}: {props.get('value')}"
    if node_type in ticket_types():
        return " · ".join(str(props[key]) for key in ("title", "state", "status", "opened_at", "created_at")
                          if props.get(key))[:300]
    return str(props.get("title") or props.get("number") or "")[:300]


def _presented_node(view: NodeView, matched: bool) -> dict[str, Any]:
    return {
        "id": view.node_id, "node_type": view.node_type, "display_name": view.label,
        "description": node_summary(view.node_type, view.properties), "degree": 0,
        "trust_level": "deterministic", "matched": matched, "layer": view.layer,
    }


async def _edges(db: AsyncSession, statement, limit: int = MAX_CANDIDATES) -> list:
    return list((await db.execute(statement.order_by(KnowledgeStructuredEdge.edge_key).limit(limit))).scalars().all())


async def _sample(db: AsyncSession, statement, limit: int) -> tuple[list, bool]:
    # One row of lookahead tells a full sample from a cut one without counting.
    rows = await _edges(db, statement, limit=limit + 1)
    return rows[:limit], len(rows) > limit


def _touching(node_ids):
    return or_(KnowledgeStructuredEdge.source_id.in_(node_ids), KnowledgeStructuredEdge.target_id.in_(node_ids))


async def _candidates(db: AsyncSession, auth: AuthorizedWorkspace, layers: tuple[str, ...], query: str, focus: str,
                      max_nodes: int, page: int) -> tuple[list, MatchPage | None, bool]:
    project_id = auth.project_id
    profile_id = await workspace_profile_id(db, project_id)
    edge, node = KnowledgeStructuredEdge, KnowledgeStructuredNode
    base = select(edge).where(edge.project_id == project_id, edge.profile == profile_id, edge.layer.in_(layers))
    if focus:
        return await _edges(db, base.where(_touching([focus]))), None, False
    if query:
        matches = await match_page(db, auth, profile_id=profile_id, layers=layers, query=query,
                                   max_nodes=max_nodes, page=page)
        found = await _edges(db, base.where(_touching(matches.node_ids))) if matches.node_ids else []
        return found, matches, False
    seeds_by_type, sample_cut = await domain_seeds(db, project_id, profile_id, layers)
    per_layer: list[list] = []
    for layer in layers:
        found = []
        per_layer.append(found)
        for edge_type in _OVERVIEW.get(layer, ()):
            statement = base.where(edge.layer == layer, edge.edge_type == edge_type)
            if edge_type in _SPINE_SOURCES:
                spine = select(node.node_id).where(
                    node.project_id == project_id, node.node_type.in_(_SPINE_SOURCES[edge_type])
                )
                statement = statement.where(edge.source_id.in_(spine))
            rows, cut = await _sample(db, statement, 100)
            found.extend(rows)
            sample_cut = sample_cut or cut
    # Each node type's best-connected nodes, a few edges each, after the spines in every round.
    for seeds in seeds_by_type.values():
        rows, cut = await _sample(db, base.where(_touching(seeds)), PER_TYPE * 4)
        per_layer.append(rows)
        sample_cut = sample_cut or cut
    # Layers take turns, so a bounded overview shows every requested layer, not the first one only.
    interleaved = [edge for group in zip_longest(*per_layer) for edge in group if edge is not None]
    unique = {item.id: item for item in interleaved}
    # Other groups can recover a capped sample. Probe for just one missing edge in that case.
    if sample_cut and len(unique) < MAX_CANDIDATES:
        missing = base.with_only_columns(edge.id).where(edge.id.not_in(list(unique))).limit(1)
        sample_cut = (await db.scalar(missing)) is not None
    return list(unique.values()), None, sample_cut


async def structured_explorer(
    db: AsyncSession, *, authorized: AuthorizedWorkspace, query: str, focus_node_id: str, max_nodes: int,
    layers: tuple[str, ...] = LAYERS, page: int = 0,
) -> dict[str, Any]:
    layers = tuple(layer for layer in layers if layer in LAYERS)
    if not layers:
        return {"state": "not_requested", "nodes": [], "edges": [], "truncated": False, "matches": None}
    query = query.strip().casefold()[:500]
    edges, matches, sample_cut = await _candidates(db, authorized, layers, query, focus_node_id, max_nodes, page)
    truncated = (sample_cut or len(edges) >= MAX_CANDIDATES
                 or bool(matches and matches.total > len(matches.node_ids)))
    seeds = matches.node_ids if matches else (focus_node_id,) if focus_node_id else ()
    edges, _ = await visible_edges(db, authorized, edges)
    nodes = await visible_nodes(
        db, authorized, {e.source_id for e in edges} | {e.target_id for e in edges} | set(seeds)
    )
    # What was asked for comes first and needs no relationship; neighbours fill the rest of the window.
    shown = {seed: _presented_node(nodes[seed], bool(query)) for seed in seeds
             if seed in nodes and (query or nodes[seed].layer in layers)}
    kept = []
    for edge in edges:
        if edge.source_id not in nodes or edge.target_id not in nodes:
            continue
        new = {edge.source_id, edge.target_id} - shown.keys()
        if len(shown) + len(new) > max_nodes or len(kept) >= MAX_EDGES:
            truncated = True
            continue
        for node_id in (edge.source_id, edge.target_id):
            if node_id not in shown:
                view = nodes[node_id]
                shown[node_id] = _presented_node(view, bool(query and query in view.label.casefold()))
            shown[node_id]["degree"] += 1
        kept.append(edge)
    citations = await presented_citations(db, authorized, [cite for edge in kept for cite in cites_of(edge.citations)])
    presented = []
    for edge in kept:
        cited = [citations[cite] for cite in cites_of(edge.citations) if cite in citations]
        if not cited or len(cited) != len(cites_of(edge.citations)):
            truncated = True
            continue
        primary = cited[0]
        presented.append({
            "id": edge.id, "source": edge.source_id, "target": edge.target_id, "edge_type": edge.edge_type,
            "description": describe(edge.edge_type, nodes[edge.source_id].label, nodes[edge.target_id].label,
                                    edge.properties),
            "layer": edge.layer, **{key: primary.get(key) for key in _PROVENANCE}, "citations": cited,
        })
    state = "ok" if shown else "no_matches" if query or focus_node_id else "not_built"
    return {"state": state, "nodes": list(shown.values()), "edges": presented, "truncated": truncated,
            "matches": matches.stats() if matches else None}


async def structured_node_detail(db: AsyncSession, *, authorized: AuthorizedWorkspace, node_id: str) -> dict | None:
    graph = await structured_explorer(db, authorized=authorized, query="", focus_node_id=node_id, max_nodes=150)
    nodes = {node["id"]: node for node in graph["nodes"]}
    if node_id not in nodes:
        views = await visible_nodes(db, authorized, {node_id})
        if node_id not in views:
            return None
        nodes[node_id] = _presented_node(views[node_id], False)
    view = (await visible_nodes(db, authorized, {node_id}))[node_id]
    relations, claims = [], []
    for edge in graph["edges"]:
        provenance = {key: edge.get(key) for key in _PROVENANCE}
        outgoing = edge["source"] == node_id
        peer = nodes[edge["target"] if outgoing else edge["source"]]
        relations.append({"edge_type": edge["edge_type"], "direction": "out" if outgoing else "in",
                          "peer_id": peer["id"], "peer_name": peer["display_name"], "peer_type": peer["node_type"],
                          "description": edge["description"], "citations": edge["citations"], **provenance})
        claims.append({"claim_type": edge["edge_type"], "statement": edge["description"],
                       "valid_from_label": None, "valid_until_label": None, **provenance})
    own = await presented_citations(db, authorized, [view.cite] if view.cite else [])
    properties = {key: value for key, value in view.properties.items() if key != "stub" and value not in (None, "", [])}
    return {
        **nodes[node_id], "workspace_id": authorized.project_id, "state": "ok", "truncated": graph["truncated"],
        "status": "deterministic", "properties": properties, "aliases": [],
        "citation": own.get(view.cite) if view.cite else None,
        "source_refs": sorted({edge["cite_as"] for edge in graph["edges"] if edge.get("cite_as")}),
        "claims": claims, "relations": relations,
    }


__all__ = ["node_summary", "structured_explorer", "structured_node_detail"]
