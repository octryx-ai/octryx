"""Portable, revision-bound static dependency snapshots. Callers authorize inputs."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from .architecture import project_files
from .change_impact import Location, trace_changed_files
from .changes import resolve_changes
from .graph_assembly import portable_graph
from .graph_rows import index_rows, require_identifier, validate_graph
from .sql_plan import SqlPlan
from .traversal import FILE_IMPACT_DECLARATIONS, Row, explore, file_seed_limit, validate_limits


class Snapshot:
    """A single repository revision. Edge sources depend on targets."""

    def __init__(
        self, repository: str, revision: str, nodes: Iterable[Row], edges: Iterable[Row], warnings: Iterable[str] = ()
    ):
        self._repository = require_identifier(repository)
        self._revision = require_identifier(revision)
        self._nodes = index_rows(nodes)
        self._edges = index_rows(edges)
        self._warnings = tuple(dict.fromkeys(require_identifier(w) for w in warnings))
        validate_graph(self._nodes, self._edges, repository=repository, revision=revision)

    @property
    def revision(self) -> str:
        return self._revision

    @property
    def repository(self) -> str:
        return self._repository

    @classmethod
    def from_files(
        cls, repository: str, revision: str, files: Mapping[str, str], *,
        runtime_roots: Mapping[str, str] | None = None, sql_plan: SqlPlan | None = None,
        planned_sql_only: bool = False,
    ) -> Snapshot:
        graph = portable_graph(files, runtime_roots=runtime_roots, sql_plan=sql_plan, planned_sql_only=planned_sql_only)
        return cls(repository, revision, **graph)

    def as_dict(self) -> dict:
        return {
            "schema": 1,
            "repository": self.repository,
            "revision": self.revision,
            "nodes": deepcopy(list(self._nodes.values())),
            "edges": deepcopy(list(self._edges.values())),
            "warnings": list(self._warnings),
        }

    @classmethod
    def from_dict(cls, data: Row) -> Snapshot:
        if not isinstance(data, Mapping) or type(data.get("schema")) is not int or data["schema"] != 1:
            raise ValueError("unsupported snapshot schema")
        if not {"repository", "revision", "nodes", "edges"} <= data.keys() or any(
            not isinstance(data.get(k, []), list) for k in ("nodes", "edges", "warnings")
        ):
            raise ValueError("invalid snapshot fields")
        return cls(data["repository"], data["revision"], data["nodes"], data["edges"], data.get("warnings", ()))

    def _analyze(self, ids: list[str], depth: int, max_nodes: int, change: dict | None = None) -> dict[str, Any]:
        validate_limits(depth, max_nodes)
        report = {
            "repository": self.repository,
            "revision": self.revision,
            "scope": "static_dependencies",
            "warnings": list(self._warnings[:100]),
            "warning_count": len(self._warnings),
            "status": "ready",
            "truncated": False,
            "paths": [],
            "edges": [],
            "test_candidates": [],
            "limits_reached": [],
            "nodes": [],
            "seed_ids": sorted(set(ids))[:max_nodes],
            "affected_files": [],
            "review_files": [],
        }
        if change is not None:
            report["changes"] = change
        if ids:
            result = explore(self._nodes, self._edges.values(), ids, depth=depth, max_nodes=max_nodes)
            report["nodes"] = [self._nodes[k] for k in result.pop("visited")]
            report.update(result)
            report["affected_files"] = sorted({p["path"] for p in report["paths"] if p["evidence"] != "structure"})
            report["review_files"] = list(
                dict.fromkeys(
                    p["path"]
                    for p in sorted(
                        report["paths"], key=lambda p: (p["evidence"] != "static", p["distance"], p["path"])
                    )
                    if p["evidence"] != "structure"
                )
            )
        if change and change["truncated"]:
            report["limits_reached"].append("change_limit")
            report["truncated"] = True
        if report["truncated"]:
            report["status"] = "truncated"
        elif change and (change["unmatched_paths"] or change["warnings"] or not ids):
            report["status"] = "partial"
        elif not ids:
            report["status"] = "node_not_found"
        elif self._warnings:
            report["status"] = "partial"
        return deepcopy(report)

    def impact(
        self,
        query: str | None = None,
        *,
        node_id: str | None = None,
        path: str | None = None,
        depth: int = 3,
        max_nodes: int = 100,
    ) -> dict:
        """Require an exact symbol, file path or node id. Refuse ambiguous choices."""
        if not (query or path or node_id):
            raise ValueError("specify query, path or node_id")
        rows = [n for n in self._nodes.values() if path is None or n["path"] == path]
        if node_id is not None:
            rows = [n for n in rows if n["id"] == node_id]
        elif query:
            for field in ("id", "external_id", "name", "qualified_name", "route_path"):
                hits = [n for n in rows if n.get(field) == query]
                if hits:
                    break
            rows = hits
        else:
            rows = [n for n in rows if n["node_type"] == "file"]
        if len(rows) > 1:
            rows.sort(key=lambda n: (n["path"], n.get("line_start") or 0, n["id"]))
            return {
                **self._analyze([], depth, max_nodes),
                "status": "needs_clarification",
                "candidates": deepcopy(rows[:50]),
                "truncated": len(rows) > 50,
            }
        if rows and path and not query and node_id is None:
            validate_limits(depth, max_nodes)
            # A caller can reference a declaration without importing its file.
            # When not all of them fit, those used by other files matter most.
            used_elsewhere = {
                e["target_node_id"] for e in self._edges.values()
                if e["relation"] not in ("defines", "contains") and self._nodes[e["source_node_id"]]["path"] != path
            }
            declarations = sorted(
                (n["id"] for n in self._nodes.values()
                 if n["path"] == path and n["node_type"] in FILE_IMPACT_DECLARATIONS),
                key=lambda key: (key not in used_elsewhere, key),
            )
            room = file_seed_limit(max_nodes) - 1
            result = self._analyze([rows[0]["id"], *declarations[:room]], depth, max_nodes)
            if len(declarations) > room:
                result["limits_reached"].append("seed_limit")
                result.update(status="truncated", truncated=True)
            return result
        return self._analyze([n["id"] for n in rows], depth, max_nodes)

    def changes(
        self, diff: str, *, expected_revision: str, side: str = "base", depth: int = 3, max_nodes: int = 100
    ) -> dict:
        """Match a patch against the explicitly identified side's revision."""
        if expected_revision != self.revision:
            raise ValueError("diff side does not match indexed revision")
        change = resolve_changes(diff, self._nodes.values(), side=side)
        return self._analyze(change["node_ids"], depth, max_nodes, change)


@dataclass(frozen=True)
class Ref:
    repository: str
    revision: str
    node_id: str

    def key(self) -> str:
        return json.dumps([self.repository, self.revision, self.node_id], separators=(",", ":"))


@dataclass(frozen=True)
class Link:
    source: Ref
    target: Ref
    relation: str
    evidence_path: str
    line: int


class Workspace:
    """Join only pre-authorized snapshots through explicit versioned contracts."""

    def __init__(self, snapshots: Iterable[Snapshot], links: Iterable[Link]):
        self._nodes = {}
        self._edges = []
        self._revisions = {}
        self._warnings = []
        for snap in snapshots:
            repo = snap.repository
            if repo in self._revisions:
                raise ValueError("one revision per repository")
            self._revisions[repo] = snap.revision
            data = snap.as_dict()
            self._warnings.extend({"repository": repo, "warning": w} for w in data["warnings"])
            ids = {n["id"]: Ref(repo, snap.revision, n["id"]).key() for n in data["nodes"]}
            for node in data["nodes"]:
                key = ids[node["id"]]
                self._nodes[key] = {
                    **node,
                    "id": key,
                    "local_id": node["id"],
                    "repository": repo,
                    "revision": snap.revision,
                }
            for edge in data["edges"]:
                self._edges.append(
                    {
                        **edge,
                        "id": json.dumps([repo, snap.revision, edge["id"]]),
                        "source_node_id": ids[edge["source_node_id"]],
                        "target_node_id": ids[edge["target_node_id"]],
                    }
                )
        for link in links:
            if link.source.key() not in self._nodes or link.target.key() not in self._nodes:
                raise ValueError("missing or mismatched contract endpoint")
            if (
                type(link.line) is not int
                or link.line < 1
                or not any(
                    n["repository"] == link.source.repository
                    and n["path"] == link.evidence_path
                    and (n.get("line_start") or 1) <= link.line
                    and (n.get("line_end") or link.line) >= link.line
                    for n in self._nodes.values()
                )
            ):
                raise ValueError("missing contract evidence location")
            self._edges.append(
                {
                    "id": f"contract:{len(self._edges)}",
                    "relation": require_identifier(link.relation),
                    "source_node_id": link.source.key(),
                    "target_node_id": link.target.key(),
                    "path": link.evidence_path,
                    "line": link.line,
                    "confidence": "declared",
                }
            )

    def architecture(self) -> dict:
        """Return every file and the dependencies between files, independent of any change."""
        return {**project_files(self._nodes, self._edges), "warning_count": len(self._warnings)}

    def change_impact(
        self, files: Iterable[Location], *, depth: int = 3, max_nodes: int = 1000, max_files: int = 1000
    ) -> dict:
        """Return the files that depend on any of the given files, and the tests to consider, in one walk."""
        result = trace_changed_files(
            self._nodes, self._edges, files, depth=depth, max_nodes=max_nodes, max_files=max_files
        )
        return {**result, "warning_count": len(self._warnings)}

    def impact(self, source: Ref, *, depth: int = 3, max_nodes: int = 100) -> dict:
        result = explore(self._nodes, self._edges, [source.key()], depth=depth, max_nodes=max_nodes)
        result["nodes"] = [self._nodes[k] for k in result.pop("visited")]
        for item in result["paths"] + result["test_candidates"]:
            node = self._nodes[item["node_id"]]
            item.update(repository=node["repository"], revision=node["revision"])
        result.update(
            revisions=self._revisions,
            warnings=self._warnings[:100],
            warning_count=len(self._warnings),
            status="truncated" if result["truncated"] else "partial" if self._warnings else "ready",
        )
        return deepcopy(result)
