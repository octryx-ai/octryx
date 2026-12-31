"""The Workspace graph explorer over every layer: extracted (Graphiti) plus structured."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..access.authorization import AuthorizedWorkspace
from .evidence_mentions import add_mentions
from .explorer import structured_explorer
from .profile_types import LAYERS

LAYER_EXTRACTED = "extracted"
ALL_LAYERS = (*LAYERS, LAYER_EXTRACTED)
STORE = "workspace_graph"
_STRUCTURED_ID = re.compile(r"^[0-9a-f]{64}$")


class UnknownLayerError(ValueError):
    pass


def parse_layers(raw: str | None) -> tuple[str, ...]:
    items = tuple(item.strip() for item in (raw or "").split(",") if item.strip())
    if not items:
        return ALL_LAYERS
    if items == ("evidence",):
        return items
    if not set(items) <= set(ALL_LAYERS):
        raise UnknownLayerError()
    return tuple(layer for layer in ALL_LAYERS if layer in items)


def is_structured_id(node_id: str) -> bool:
    return bool(_STRUCTURED_ID.fullmatch(node_id or ""))


async def build_workspace_graph(
    db: AsyncSession,
    *,
    runtime,
    authorized: AuthorizedWorkspace,
    query: str = "",
    focus_node_id: str = "",
    max_nodes: int = 150,
    layers: tuple[str, ...] = ALL_LAYERS,
    source_page: int = 0,
    expand_node_id: str = "",
    current_node_ids: frozenset[str] = frozenset(),
    match_page: int = 0,
) -> dict[str, Any]:
    if expand_node_id:
        return await _expand(db, runtime=runtime, authorized=authorized, node_id=expand_node_id,
                             current=current_node_ids, max_nodes=max_nodes, layers=layers)
    result = await _build(db, runtime=runtime, authorized=authorized, query=query, focus_node_id=focus_node_id,
                          max_nodes=max_nodes, layers=layers, source_page=source_page, match_page=match_page)
    result["mode"] = "focus" if focus_node_id else "query" if query.strip() else "overview"
    result["additive"] = False
    return result


async def _expand(db, *, runtime, authorized, node_id, current, max_nodes, layers) -> dict[str, Any]:
    from ..temporal.visualization_queries import MAX_NODES

    budget = min(MAX_NODES, max_nodes + len(current))
    result = await _build(db, runtime=runtime, authorized=authorized, query="", focus_node_id=node_id,
                          max_nodes=budget, layers=layers)
    known = set(current) | {node_id}
    fresh = [node for node in result["nodes"] if node["id"] not in known]
    kept_new = fresh[:max_nodes]
    present = known | {node["id"] for node in kept_new}
    edges = [edge for edge in result["edges"] if edge["source"] in present and edge["target"] in present
             and ({edge["source"], edge["target"]} - set(current))]
    result["truncated"] = bool(result["truncated"] or len(fresh) > max_nodes)
    result["nodes"], result["edges"] = kept_new, edges
    result["stats"].update({
        "shown_nodes": len(kept_new), "shown_edges": len(edges),
        "node_types": dict(Counter(node["node_type"] for node in kept_new)),
        "edge_types": dict(Counter(edge["edge_type"] for edge in edges)),
        "layers": dict(Counter(node.get("layer", LAYER_EXTRACTED) for node in kept_new)),
    })
    if result["state"] == "ok" and not edges:
        result["state"] = "no_matches"  # nothing new around this node
    result.update({"mode": "expand", "additive": True, "expand_node_id": node_id})
    return result


def _merge_structured(result, structured, max_nodes):
    present = {node["id"] for node in result["nodes"]}
    for node in structured["nodes"]:
        if node["id"] not in present and len(present) < max_nodes:
            result["nodes"].append(node)
            present.add(node["id"])
    dropped = [node for node in structured["nodes"] if node["id"] not in present]
    matches = structured["matches"]
    if matches and any(node["matched"] for node in dropped):
        matches["has_next"] = True
    added = [edge for edge in structured["edges"] if edge["source"] in present and edge["target"] in present]
    result["edges"].extend(added)
    result["truncated"] = bool(result["truncated"] or structured["truncated"] or dropped
                               or len(added) < len(structured["edges"]))


def _update_visible_stats(result, folded):
    nodes, edges = result["nodes"], result["edges"]
    if folded:
        result["match_ids"] = [node["id"] for node in nodes if node.get("matched")]
    for edge in edges:
        edge["basis"] = {"evidence": "mention", LAYER_EXTRACTED: "extracted"}.get(edge["layer"], "structured")
    result["stats"].update({
        "shown_nodes": len(nodes), "shown_edges": len(edges),
        "matched_nodes": len(result["match_ids"]) if folded else None,
        "node_types": dict(Counter(node["node_type"] for node in nodes)),
        "edge_types": dict(Counter(edge["edge_type"] for edge in edges)),
        "layers": dict(Counter(node["layer"] for node in nodes)),
    })


async def _build(db, *, runtime, authorized, query, focus_node_id, max_nodes, layers, source_page=0,
                 match_page=0) -> dict[str, Any]:
    from ..temporal.visualization import _empty, build_current_graph

    structured_focus = is_structured_id(focus_node_id)
    folded = query.strip().casefold()[:500]
    extracted = None
    paged = bool(source_page or match_page)
    if not paged and LAYER_EXTRACTED in layers and not structured_focus and runtime is not None:
        extracted = await build_current_graph(db, runtime=runtime, authorized=authorized, query=query,
                                              focus_node_id=focus_node_id, max_nodes=max_nodes)
    structured = None
    wanted = tuple(layer for layer in layers if layer in LAYERS)
    if not source_page and wanted and (not focus_node_id or structured_focus):
        structured = await structured_explorer(db, authorized=authorized, query=query, focus_node_id=focus_node_id,
                                               max_nodes=max_nodes, layers=wanted, page=match_page)
    result = extracted or _empty(authorized.project_id, "not_requested", query=folded)
    for item in (*result["nodes"], *result["edges"]):
        item.setdefault("layer", LAYER_EXTRACTED)
    if structured is not None:
        _merge_structured(result, structured, max_nodes)
    mentions = not match_page and layers in (ALL_LAYERS, ("evidence",))
    if mentions and (not focus_node_id or focus_node_id.startswith("mention-")):
        await add_mentions(db, authorized, result, query.strip()[:500], focus_node_id, max_nodes, source_page)
    _update_visible_stats(result, folded)
    extracted_state = extracted["state"] if extracted else "not_requested"
    structured_state = structured["state"] if structured else "not_requested"
    result["layer_states"] = {LAYER_EXTRACTED: extracted_state, "structured": structured_state}
    if result["nodes"]:
        result["state"] = "ok"
    elif "no_matches" in (extracted_state, structured_state):
        result["state"] = "no_matches"
    elif extracted is not None and extracted_state not in ("ok", "not_extracted"):
        result["state"] = extracted_state
    else:
        result["state"] = "not_extracted"
    result["store"] = STORE
    result["stats"].update({
        # Kept for clients of the response contract: a read never counts the whole Workspace graph.
        "totals_by_store": {"extracted": None, "structured": None},
        "structured_matches": structured["matches"] if structured else None,
    })
    return result


__all__ = ["ALL_LAYERS", "LAYER_EXTRACTED", "STORE", "UnknownLayerError", "build_workspace_graph",
           "is_structured_id", "parse_layers"]
