"""Read an authorized repository snapshot from disk for the portable graph assembly."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from octryx_code_intelligence.contract_evidence import attach_indexed_routes
from octryx_code_intelligence.external_analysis import external_code_graph
from octryx_code_intelligence.graph_assembly import code_graph
from octryx_code_intelligence.resources import MAX_FILE_CHARS, MAX_SQL_CHARS, MAX_TOTAL_CHARS
from octryx_code_intelligence.sql_manifest import SQL_PLAN_PATH, load_sql_plan
from octryx_code_intelligence.sql_plan import SqlPlan

from .resource_diagnostics import summarize_resource_diagnostics, unresolved_resource_count
from .storage_runtime import _coerce_list

if TYPE_CHECKING:
    from .graph_external import ExternalInputs


def build_native_code_graph_payload(
    *, repo_root: Path, snapshot: dict[str, Any], external_inputs: ExternalInputs | None = None
) -> dict[str, Any]:
    # Extract the graph. With ``external_inputs``, incomplete or conflicting input raises ``ValueError``.
    files = [item for item in _coerce_list(snapshot.get("files")) if isinstance(item, dict) and item.get("path")]
    sources = {
        item["path"]: _contained_path(repo_root, item["path"], kind="source").read_text(
            encoding="utf-8-sig", errors="replace"
        )
        for item in files
    }
    resources = _coerce_list(snapshot.get("graph_resources"))
    if snapshot.get("graph_sql_plan_omitted"):
        raise ValueError("SQL plan exists but is not an authorized, readable resource")
    if external_inputs is not None and external_inputs.sql_plan is not None:
        if any(item["path"] == SQL_PLAN_PATH for item in resources):
            raise ValueError("Host SQL plan conflicts with the repository SQL plan")
    resource_texts, warnings, plan = _read_resources(repo_root, resources)
    if snapshot.get("graph_scan_incomplete"):
        warnings.append("repository scan omitted oversized or unreadable input")
    if external_inputs is not None:
        if warnings:
            raise ValueError("External analysis requires complete repository inputs")
        graph = _external_graph(files, sources, resources, resource_texts, plan=plan, external=external_inputs)
    elif plan is not None:
        graph = _planned_graph(files, sources, resources, resource_texts, plan=plan)
    else:
        graph = code_graph(files, sources, resources, resource_texts)
    if not snapshot.get("graph_scan_incomplete"):
        attach_indexed_routes(graph["nodes"], sources)
    diagnostics, warning_sample = summarize_resource_diagnostics(
        graph.get("resource_diagnostics"), graph["warnings"], local_warnings=warnings
    )
    if external_inputs is not None and diagnostics["scan_incomplete"]:
        raise ValueError("External analysis did not complete")
    return {
        "nodes": graph["nodes"],
        "edges": graph["edges"],
        "unresolved_references": graph["unresolved_references"],
        "resource_diagnostics": diagnostics,
        "resource_warnings": warning_sample,
        "backend": "code_graph",
        "extractor": "native",
        "node_count": len(graph["nodes"]),
        "edge_count": len(graph["edges"]),
        "unresolved_reference_count": len(graph["unresolved_references"]) + unresolved_resource_count(diagnostics),
        **({"external_digest": external_inputs.digest} if external_inputs is not None else {}),
    }


def _external_graph(
    files: list[dict[str, Any]],
    sources: dict[str, str],
    resources: list[dict[str, Any]],
    resource_texts: dict[str, str],
    *,
    plan: SqlPlan | None,
    external: ExternalInputs,
) -> dict[str, Any]:
    try:
        if external.sql_plan is not None:
            plan = load_sql_plan(external.sql_plan, resource_texts)
        graph = external_code_graph(
            files,
            sources,
            resources,
            resource_texts,
            config=external.config,
            profile=external.profile,
            schemas=external.schemas,
            sql_plan=plan,
        )
        virtual = set(graph["external_context"]["paths"])
        for node in graph["nodes"]:
            if node.get("path") in virtual:
                metadata = node.setdefault("metadata", {})
                metadata.pop("content_sha256", None)
                metadata["external_schema"] = True
        return graph
    except ValueError:
        pass  # Raised below, so the original error and the input it may name are not chained.
    raise ValueError("Graph extraction failed with the configured external inputs")


def _planned_graph(*inputs: Any, plan: SqlPlan) -> dict[str, Any]:
    try:
        return code_graph(*inputs, sql_plan=plan, planned_sql_only=True)
    except ValueError:
        pass  # Raised below, so the original error and the path it may name are not chained.
    raise ValueError("Graph extraction failed with an active SQL plan")


def _contained_path(root: Path, path: str, *, kind: str) -> Path:
    absolute = root / path
    if absolute.is_symlink() or not absolute.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"invalid {kind} path")
    return absolute


def _read_resources(root: Path, resources: list[dict[str, Any]]) -> tuple[dict[str, str], list[str], SqlPlan | None]:
    # Read plan inputs first, then remaining resources. Preserve snapshot order in the result.
    reader = _ResourceReader(root, resources)
    plan = None
    if any(item["path"] == SQL_PLAN_PATH for item in resources):
        text = reader.get(SQL_PLAN_PATH)
        if text is None:
            raise ValueError("SQL plan could not be read completely")
        plan = load_sql_plan(text, reader)
    texts, warnings = reader.read_all()
    return texts, warnings, plan


class _ResourceReader(Mapping[str, str]):
    # Read listed resources on first lookup, each at most once, within the shared input limit.
    # Looking up a path that is not listed or could not be read completely raises ``KeyError``.

    def __init__(self, root: Path, resources: list[dict[str, Any]]) -> None:
        self._root = root
        self._sizes: dict[str, int] = {item["path"]: item["size_bytes"] for item in resources}
        self._remaining = MAX_TOTAL_CHARS
        self._texts: dict[str, str] = {}
        self._warnings: dict[str, str] = {}

    def __getitem__(self, path: str) -> str:
        listed = self._sizes[path]
        if path not in self._texts and path not in self._warnings:
            self._read(path, listed)
        return self._texts[path]

    def __iter__(self) -> Iterator[str]:
        return iter(self._sizes)

    def __len__(self) -> int:
        return len(self._sizes)

    def read_all(self) -> tuple[dict[str, str], list[str]]:
        # Read what is left in list order and return the result of ``_read_resources``.
        # A path still competes with other deployment suffixes when its contents cannot be scanned.
        texts = {path: self.get(path, "") for path in self._sizes}
        return texts, [self._warnings[path] for path in self._sizes if path in self._warnings]

    def _read(self, path: str, listed: int) -> None:
        absolute = _contained_path(self._root, path, kind="resource")
        limit = MAX_SQL_CHARS if absolute.suffix.lower() == ".sql" else MAX_FILE_CHARS
        if not 0 <= listed <= min(self._remaining, limit):
            self._warnings[path] = f"file only, resource input limit reached: {path}"
            return
        self._remaining -= listed
        try:
            with absolute.open("rb") as stream:
                data = stream.read(listed + 1)
            if len(data) != listed:
                self._warnings[path] = f"file only, resource size changed: {path}"
            else:
                self._texts[path] = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        except (OSError, UnicodeError):
            self._warnings[path] = f"unreadable resource: {path}"
