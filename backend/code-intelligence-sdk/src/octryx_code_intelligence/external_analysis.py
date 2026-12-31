"""Explicit external inputs for one authorized repository revision and one runtime environment."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .deployment import configuration_report
from .entities import entity_report
from .external_manifest import ExternalConfig
from .external_schema import bind_schemas
from .graph_assembly import _assemble_native, _declaration_inputs, _reference_inputs
from .graph_rows import require_identifier
from .languages import language_graph
from .resource_paths import canonical_path
from .resources import MAX_FILES, _node
from .runtime_gaps import RuntimeGapReport, runtime_reference_gaps
from .snapshot import Snapshot
from .sql_gaps import SqlGapReport, SqlGapsIncompleteError, sql_reference_gaps
from .sql_plan import SqlPlan


@dataclass(frozen=True, slots=True)
class ExternalAnalysis:
    """The source revision stays separate from the snapshot's composite evidence revision."""

    snapshot: Snapshot
    revision: str
    profile: str | None
    external_paths: tuple[str, ...]
    sql: SqlGapReport | None
    runtime: RuntimeGapReport
    incomplete: bool


def _prepare(files, config, profile, schemas, plan):
    if not isinstance(config, ExternalConfig) or (plan is not None and not isinstance(plan, SqlPlan)):
        raise ValueError("invalid analysis configuration")
    if not isinstance(files, Mapping) or len(files) > MAX_FILES:
        raise ValueError("invalid repository inventory")
    if any(not isinstance(p, str) or canonical_path(p) != p for p in files):
        raise ValueError("expected canonical repository paths")
    if schemas is None:
        schemas = {}
    if not isinstance(schemas, Mapping):
        raise ValueError("expected a mapping of authorized schema texts")
    roots = {}
    if config.profiles or profile is not None:
        chosen = next((p for p in config.profiles if p.name == profile), None)
        if chosen is None or not isinstance(profile, str):
            raise ValueError("select exactly one known runtime profile")
        roots = chosen.bindings()
    external = {}
    if config.schemas:
        if plan is None:
            raise ValueError("external schemas require an explicit SQL plan")
        plan, external = bind_schemas(files, plan, config.schemas, schemas)
    elif schemas:
        raise ValueError("unexpected external schema sources")
    if len(files) + len(external) > MAX_FILES:
        raise ValueError("combined file limit exceeded")
    return plan, external, roots


def _fingerprint(plan, external, profile, roots):
    databases = [
        (sorted(db.baseline), db.migrations, db.default_schema, db.dialect) for db in plan.databases
    ] if plan else None
    hashes = {
        path: hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest() for path, text in external.items()
    }
    data = json.dumps([databases, hashes, profile, roots], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def analyze_external(
    repository: str, revision: str, files: Mapping[str, str], *, config: ExternalConfig,
    profile: str | None = None, schemas: Mapping[str, str] | None = None, sql_plan: SqlPlan | None = None,
) -> ExternalAnalysis:
    """Build a snapshot and gap reports from caller-authorized text. No network, filesystem or SQL execution.

    A plan restricts SQL analysis to its listed files and bound baselines. Without a plan, normal
    unplanned extraction applies and the per-database report is absent. No profile is selected implicitly.
    """
    require_identifier(repository)
    require_identifier(revision)
    plan, external, roots = _prepare(files, config, profile, schemas, sql_plan)
    inventory = {**files, **external}
    inputs = _declaration_inputs(inventory, plan, plan is not None)
    texts = _reference_inputs(files, inputs)
    references, runtime_status = configuration_report(texts, runtime_roots=roots, strict_runtime=profile is not None)
    if {row["path"] for row in references["nodes"]} != set(files):
        raise ValueError("expected unique canonical repository paths")
    for index, node in enumerate(references["nodes"]):
        if node["path"] not in inputs:
            references["nodes"][index] = _node(node["path"], files[node["path"]])
    for path, text in sorted(external.items()):
        references["nodes"].append({**_node(path, text), "external_schema": True})
    declarations, sql_status = entity_report(inputs, sql_plan=plan)
    try:
        sql = sql_reference_gaps(inputs, sql_plan=plan) if plan else None
    except SqlGapsIncompleteError:
        sql = None
    runtime = runtime_reference_gaps(texts, runtime_roots=roots, strict_runtime=profile is not None)
    if (sql and sql.unresolved != sql_status.unresolved) or runtime.unresolved != runtime_status.unresolved:
        raise ValueError("inconsistent external analysis")
    parts = (references, declarations, language_graph(files))
    rows = {key: [row for part in parts for row in part[key]] for key in ("nodes", "edges", "warnings")}
    identity = _fingerprint(plan, external, profile, roots)
    snapshot = Snapshot(repository, f"{revision}@{identity}", **rows)
    return ExternalAnalysis(snapshot, revision, profile, tuple(sorted(external)), sql, runtime,
                            sql_status.incomplete or runtime.incomplete or (plan is not None and sql is None))


def external_code_graph(
    files: Sequence[dict[str, Any]], sources: Mapping[str, str], resources: Sequence[dict[str, Any]],
    resource_texts: Mapping[str, str], *, config: ExternalConfig, profile: str | None = None,
    schemas: Mapping[str, str] | None = None, sql_plan: SqlPlan | None = None,
) -> dict[str, Any]:
    """Native code_graph with the same evidence selection as analyze_external."""
    if len(files) != len(sources) or len(resources) != len(resource_texts) or set(sources).intersection(resource_texts):
        raise ValueError("ambiguous native inventory")
    for items, texts in ((files, sources), (resources, resource_texts)):
        if {item["path"] for item in items} != set(texts):
            raise ValueError("inconsistent native inventory")
    plan, external, roots = _prepare({**sources, **resource_texts}, config, profile, schemas, sql_plan)
    if plan:
        plan.validate({**resource_texts, **external})
    graph = _assemble_native(files, sources, resources, resource_texts, roots, plan, plan is not None, external,
                             strict_runtime=profile is not None)
    graph["external_context"] = {"profile": profile, "paths": sorted(external),
                                 "fingerprint": _fingerprint(plan, external, profile, roots)}
    return graph


__all__ = ["external_code_graph"]
