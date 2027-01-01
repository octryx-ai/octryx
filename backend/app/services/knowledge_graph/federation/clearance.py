"""Which rows a portable package may hold: the shared export control, applied when writing and again when reading."""

from __future__ import annotations

from typing import Any

from ...engineering_knowledge import apply_federation_export_control_to_fact

# Signed with the package. Packages without it predate the source checks, so their unlabelled rows prove nothing.
EXPORT_CONTROL = {"policy_engine": "entity_graph_export_control.v1"}
# Ticket keys, URLs and repository paths are the identity of many entities; masking them would merge unrelated nodes.
_POLICY = {"redact_urls": False, "redact_ticket_keys": False, "redact_repository_paths": False}


def cleared(row: dict[str, Any]) -> dict[str, Any] | None:
    redacted, decision = apply_federation_export_control_to_fact(row, export_policy=_POLICY)
    return redacted if decision["action"] in {"exportable", "redacted"} else None


def _screened(row: dict[str, Any]) -> dict[str, Any] | None:
    clean = cleared(row)
    if clean is None:
        return None
    return {key: clean[key] for key in row if key in clean}


def _is_public(entry: dict[str, Any]) -> bool:
    return str(entry.get("classification") or "").strip().lower() == "public"


def admissible_rows(
    package: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    proven = package.get("export_control") == EXPORT_CONTROL
    withheld = {"nodes": 0, "claims": 0, "edges": 0}
    nodes: list[dict[str, Any]] = []
    for entry in package.get("nodes") or []:
        if not isinstance(entry, dict):
            continue
        own = {key: value for key, value in entry.items() if key != "claims"}
        screened = _screened(own) if proven or _is_public(entry) else None
        if screened is None:
            withheld["nodes"] += 1
            continue
        claims = [claim for claim in entry.get("claims") or [] if isinstance(claim, dict)]
        kept = [row for claim in claims if proven and (row := _screened(claim)) is not None]
        withheld["claims"] += len(claims) - len(kept)
        nodes.append({**screened, "claims": kept})
    edges = [edge for edge in package.get("edges") or [] if isinstance(edge, dict)]
    kept_edges = [row for edge in edges if proven and (row := _screened(edge)) is not None]
    withheld["edges"] = len(edges) - len(kept_edges)
    return nodes, kept_edges, withheld


__all__ = ["EXPORT_CONTROL", "admissible_rows", "cleared"]
