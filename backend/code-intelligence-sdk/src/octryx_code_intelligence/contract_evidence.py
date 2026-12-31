"""Attach HTTP contract evidence to the declarations of a snapshot, and read it back.

Evidence is a field on an existing declaration row. A separate node per call would hide the function
around it when a diff is matched to the innermost symbol.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .contract_model import METHODS, Evidence, Extraction, normalize_route
from .contract_mounts import Prefixes, python_prefixes
from .contract_python import python_contracts
from .contract_script import script_contracts
from .resources import MAX_FILE_CHARS
from .row_shapes import portable_node
from .snapshot import Snapshot
from .traversal import CODE_DECLARATIONS, Row

__all__ = [
    "EVIDENCE_FIELD",
    "MAX_EVIDENCE",
    "Site",
    "attach_contract_evidence",
    "attach_indexed_routes",
    "contract_snapshot",
    "read_sites",
]

EVIDENCE_FIELD = "http_contracts"
MAX_EVIDENCE = 50_000

_READERS = {
    ".py": python_contracts,
    ".js": script_contracts,
    ".jsx": script_contracts,
    ".ts": script_contracts,
    ".tsx": script_contracts,
}
_OPERATIONS = CODE_DECLARATIONS - {"route"}


@dataclass(frozen=True, slots=True)
class Site:
    """Verified-in-source evidence together with the declaration that owns it."""

    node_id: str
    path: str
    operation: str
    side: str
    method: str
    route: str
    line: int
    complete: bool


def _span(row: Row) -> tuple[int, int] | None:
    start, end = row.get("line_start"), row.get("line_end")
    return (start, end) if type(start) is int and type(end) is int else None


def _owner(item: Evidence, declarations: list[dict[str, Any]]) -> dict[str, Any] | None:
    if item.handler is not None:
        found = [
            row
            for row in declarations
            if row.get("name") == item.handler
            and (item.handler_line is None or row.get("line_start") == item.handler_line)
        ]
        return found[0] if len(found) == 1 else None
    around = [
        (span[1] - span[0], row) for row in declarations if (span := _span(row)) and span[0] <= item.line <= span[1]
    ]
    smallest = min((size for size, _ in around), default=None)
    found = [row for size, row in around if size == smallest]
    return found[0] if len(found) == 1 else None


def _extract(path: str, text: str, prefixes: Prefixes) -> Extraction | None:
    reader = _READERS.get("." + path.rsplit(".", 1)[-1].lower())
    if reader is None or len(text) > MAX_FILE_CHARS:
        return None
    if reader is python_contracts:
        return python_contracts(text, prefixes=prefixes)
    return reader(text)


def attach_contract_evidence(
    nodes: Iterable[Row], files: Mapping[str, str], *, all_sources: bool = True
) -> tuple[list[dict[str, Any]], list[str]]:
    """Return copied rows with fresh evidence, and warnings.

    The caller guarantees that ``nodes`` were indexed from exactly these ``files``. Evidence already
    present on a row is discarded, because it may describe other source text. Set ``all_sources`` to
    False when the index read more files than these: an absent file can mount or prefix a Python
    route, so none of those routes is then complete.
    """
    return _attach(nodes, files, python_prefixes(files) if all_sources else {})


def attach_indexed_routes(nodes: list[dict[str, Any]], files: Mapping[str, str]) -> None:
    """Store evidence in native metadata while the entire authorized source set is available."""
    prefixes = python_prefixes(files)
    selected = [n for n in nodes if n.get("path") in prefixes and n.get("kind") in _OPERATIONS]
    rows, warnings = _attach(map(portable_node, selected), {p: files[p] for p in prefixes}, prefixes)
    if any(w.startswith("contract evidence limit reached") for w in warnings):
        return
    for node, row in zip(selected, rows, strict=True):
        if EVIDENCE_FIELD in row:
            node.setdefault("metadata", {})[EVIDENCE_FIELD] = row[EVIDENCE_FIELD]


def _attach(
    nodes: Iterable[Row], files: Mapping[str, str], prefixes: dict[str, Prefixes]
) -> tuple[list[dict[str, Any]], list[str]]:
    rows = [{key: value for key, value in row.items() if key != EVIDENCE_FIELD} for row in nodes]
    declarations: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("node_type") in _OPERATIONS:
            declarations[row["path"]].append(row)
    warnings: list[str] = []
    total = 0
    for path, text in sorted(files.items()):
        try:
            extraction = _extract(path, text, prefixes.get(path, {}))
        except ValueError:
            warnings.append(f"contract evidence unreadable: {path}")
            continue
        if extraction is None:
            continue
        open_sites = extraction.unresolved
        for item in dict.fromkeys(extraction.evidence):
            owner = _owner(item, declarations[path])
            if owner is None:
                open_sites += 1
                continue
            if total >= MAX_EVIDENCE:
                warnings.append(f"contract evidence limit reached: {path}")
                return rows, warnings
            total += 1
            owner.setdefault(EVIDENCE_FIELD, []).append(
                {
                    "side": item.side,
                    "method": item.method,
                    "route": item.route,
                    "line": item.line,
                    "complete": item.complete,
                }
            )
        if open_sites:
            warnings.append(f"{open_sites} HTTP calls or routes without contract evidence: {path}")
    return rows, warnings


def contract_snapshot(repository: str, revision: str, files: Mapping[str, str], **options: Any) -> Snapshot:
    """Build ``Snapshot.from_files`` with contract evidence from the same text. Options pass through."""
    data = Snapshot.from_files(repository, revision, files, **options).as_dict()
    nodes, warnings = attach_contract_evidence(data["nodes"], files)
    return Snapshot(repository, revision, nodes, data["edges"], [*data["warnings"], *warnings])


def _site(node: Row, row: object) -> Site | None:
    operation = node.get("qualified_name") or node.get("name")
    if (
        not isinstance(row, Mapping)
        or not isinstance(operation, str)
        or node.get("node_type") not in _OPERATIONS
        or row.get("side") not in ("consumer", "provider")
        or not isinstance(row.get("method"), str)
        or row["method"] not in METHODS
        or not isinstance(row.get("route"), str)
        or normalize_route(row["route"]) != row["route"]
        or type(row.get("line")) is not int
        or row["line"] < 1
        or type(row.get("complete")) is not bool
    ):
        return None
    return Site(node["id"], node["path"], operation, row["side"], row["method"], row["route"], row["line"],
                row["complete"])  # fmt: skip


def read_sites(snapshot: Snapshot) -> tuple[list[Site], int]:
    """Return valid evidence and the number of malformed rows. Stored snapshots are untrusted input."""
    sites: list[Site] = []
    malformed = 0
    for node in snapshot.as_dict()["nodes"]:
        rows = node.get(EVIDENCE_FIELD)
        if rows is None:
            continue
        if not isinstance(rows, list):
            malformed += 1
            continue
        for row in rows:
            site = _site(node, row)
            if site is None:
                malformed += 1
            else:
                sites.append(site)
    return list(dict.fromkeys(sites)), malformed
