"""What the source references of a graph row are worth to one viewer."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

STATE_NONE = "none"
STATE_UNVERIFIED = "unverified"
STATE_PARTIAL = "partially_verified"
STATE_VERIFIED = "verified"

Citations = Mapping[str, dict[str, Any]]
# (Workspace id, references of its rows) -> the citations this viewer may see, by reference. Injected by the caller,
# because the evidence ledger is outside this package.
CitationLookup = Callable[[str, frozenset[str]], Awaitable[Citations]]


def _text_refs(source_refs: Any) -> list[str]:
    return list(dict.fromkeys(ref for ref in source_refs or [] if isinstance(ref, str)))


def provenance_of(source_refs: Any, citations: Citations) -> dict[str, Any]:
    refs = list(source_refs or [])
    matched = {ref: citations[ref] for ref in _text_refs(refs) if ref in citations}
    links = [item for item in matched.values() if item.get("scope") == "source_only"]
    paths = [item for item in matched.values() if item.get("scope") == "repository_path"]
    passages = {
        ref: item for ref, item in matched.items() if item.get("scope") not in ("source_only", "repository_path")
    }
    unverified = sum(not (isinstance(ref, str) and ref in passages) for ref in refs)
    if not refs:
        state = STATE_NONE
    elif paths and not passages:
        state = "repository_path"
    elif not passages:
        state = "source_only" if links else STATE_UNVERIFIED
    else:
        state = STATE_PARTIAL if unverified else STATE_VERIFIED
    result = {"state": state, "unverified_count": unverified, "citations": list(passages.values())}
    if paths:
        result["path_evidence"] = paths
    if links:
        result["source_links"] = links
    return result


class ProvenanceBatch:

    def __init__(self) -> None:
        self._rows: list[tuple[dict[str, Any], str, Any]] = []
        self._edges = defaultdict(list)

    def add(self, payload: dict[str, Any], row: Any) -> dict[str, Any]:
        self._rows.append((payload, row.project_id or "", row.source_refs))
        if row.project_id and hasattr(row, "edge_type"):
            self._edges[row.project_id].append((payload, row))
        return payload

    async def attach(self, lookup: CitationLookup | None) -> None:
        wanted: dict[str, set[str]] = defaultdict(set)
        for _payload, project_id, source_refs in self._rows:
            if project_id:
                wanted[project_id].update(_text_refs(source_refs))
        resolved: dict[str, Citations] = {}
        if lookup is not None:
            for project_id, refs in sorted(wanted.items()):
                if refs:
                    resolved[project_id] = await lookup(project_id, frozenset(refs))
        overrides = {}
        recover = getattr(lookup, "recover", None)
        if recover:
            for workspace, items in self._edges.items():
                links = resolved.get(workspace, {})
                if not any(item.get("scope") == "source_only" for item in links.values()):
                    continue
                evidence = await recover(workspace, [row for _, row in items], links)
                for payload, edge in items:
                    overrides[id(payload)] = {
                        ref: evidence[edge.id, ref]
                        for ref in _text_refs(edge.source_refs)
                        if (edge.id, ref) in evidence
                    }
        for payload, project_id, source_refs in self._rows:
            citations = resolved.get(project_id, {})
            if overrides.get(id(payload)):
                citations = {**citations, **overrides[id(payload)]}
            payload["provenance"] = provenance_of(source_refs, citations)
            if lookup is not None and "source_refs" in payload:
                # Stored labels can include private titles. A viewer gets only re-authorized keys.
                payload["source_refs"] = [key for key in _text_refs(source_refs) if key in citations]


__all__ = ["CitationLookup", "ProvenanceBatch", "provenance_of"]
