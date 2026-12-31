"""Combine code, resource references and resource declarations into one graph.

Callers read and authorize the files. Row order is part of the contract, because hosts store
rows in the order given here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .deployment import configuration_graph, configuration_report
from .entities import entity_report, resource_entities
from .languages import language_graph
from .native.extract import extract_native, file_node
from .row_shapes import native_declaration, native_edge
from .sql_plan import SqlPlan

__all__ = ["code_graph", "portable_graph"]


def _declaration_inputs(
    files: Mapping[str, str], plan: SqlPlan | None, planned_sql_only: bool
) -> Mapping[str, str]:
    """Restrict SQL declarations only. Keep every file for navigation and configuration references."""
    if not planned_sql_only:
        return files
    if plan is None:
        raise ValueError("planned_sql_only requires an SQL plan")
    selected = plan.select_sql(files)
    return {p: text for p, text in files.items() if not p.lower().endswith(".sql") or p in selected}


def _reference_inputs(files: Mapping[str, str], declarations: Mapping[str, str]) -> Mapping[str, str]:
    # Keep file nodes and incoming links, without scanning excluded scripts for outgoing includes.
    if files is declarations:
        return files
    return {p: text if p in declarations else "" for p, text in files.items()}


def code_graph(
    files: Sequence[dict[str, Any]],
    sources: Mapping[str, str],
    resources: Sequence[dict[str, Any]],
    resource_texts: Mapping[str, str],
    *,
    runtime_roots: Mapping[str, str] | None = None,
    sql_plan: SqlPlan | None = None,
    planned_sql_only: bool = False,
) -> dict[str, Any]:
    """Return native rows. Each file item has a ``path`` whose text is in the matching mapping.

    ``resource_diagnostics`` counts unresolved sites and distinct warnings before the warning limits
    apply, so hosts never interpret warning text. ``scan_incomplete`` says that input was not fully
    scanned, so a zero count is not verified. ``unresolved_references`` holds code rows only.
    """
    return _assemble_native(files, sources, resources, resource_texts, runtime_roots, sql_plan, planned_sql_only, {})


def _assemble_native(files, sources, resources, resource_texts, runtime_roots, sql_plan, planned_sql_only, external, *,
                     strict_runtime=False):
    """Keep authorized external DDL outside both the language and runtime inventories."""
    graph = extract_native(list(files), dict(sources))
    inventory = {**resource_texts, **external} if external else resource_texts
    inputs = _declaration_inputs(inventory, sql_plan, planned_sql_only)
    texts = _reference_inputs(resource_texts, inputs)
    references, runtime = configuration_report(
        {**sources, **texts}, runtime_roots=runtime_roots, strict_runtime=strict_runtime
    )
    declarations, sql = entity_report(inputs, sql_plan=sql_plan)
    resource_files = [
        file_node(relative_path=item["path"], language="resource", text=resource_texts[item["path"]], item=item)
        for item in resources
    ]
    for path, text in sorted(external.items()):
        row = file_node(relative_path=path, language="resource", text=text, item={})
        row["metadata"]["external_schema"] = True
        resource_files.append(row)
    return {
        "nodes": [
            *graph["nodes"],
            *resource_files,
            *(native_declaration(row) for row in declarations["nodes"] if row["node_type"] != "file"),
        ],
        "edges": [*graph["edges"], *(native_edge(row) for row in [*references["edges"], *declarations["edges"]])],
        "unresolved_references": graph["unresolved_references"],
        "warnings": [*references["warnings"], *declarations["warnings"]],
        "resource_diagnostics": {
            "unresolved_sql_count": sql.unresolved,
            "unresolved_runtime_count": runtime.unresolved,
            "warning_count": runtime.warnings + sql.warnings,
            "warnings_truncated": runtime.truncated or sql.truncated,
            "scan_incomplete": runtime.incomplete or sql.incomplete,
        },
    }


def portable_graph(
    files: Mapping[str, str], *, runtime_roots: Mapping[str, str] | None = None, sql_plan: SqlPlan | None = None,
    planned_sql_only: bool = False,
) -> dict[str, list]:
    """Return portable rows for a complete set of files with canonical relative paths."""
    inputs = _declaration_inputs(files, sql_plan, planned_sql_only)
    references = configuration_graph(_reference_inputs(files, inputs), runtime_roots=runtime_roots)
    if {row["path"] for row in references["nodes"]} != set(files):
        raise ValueError("expected unique canonical relative file paths within the file limit")
    parts = (references, resource_entities(inputs, sql_plan=sql_plan), language_graph(files))
    return {key: [row for part in parts for row in part[key]] for key in ("nodes", "edges", "warnings")}
