"""Compact terminal view of an impact report. Keep the JSON contract lossless."""

from __future__ import annotations

from typing import Any


def format_report(report: dict[str, Any], *, limit: int = 15) -> str:
    if limit < 1:
        raise ValueError("limit must be positive")
    rows = {n["id"]: n for n in report.get("nodes", [])}

    def location(node: dict) -> str:
        return f"{node.get('path') or '?'}:{node.get('line_start') or node.get('line') or 1}"

    def label(node_id: str) -> str:
        node = rows[node_id]
        return node.get("qualified_name") or node.get("name") or node.get("path") or node_id

    scope = report.get("input", {})
    revision = report.get("revision") or scope.get("revision") or ""
    lines = [f"{report['status'].upper()}  {report.get('repository', '')}  {revision}"]
    if report.get("error"):
        lines.append(report["error"])
    if scope.get("include"):
        lines.append("Files selected by " + ", ".join(scope["include"]))
    if scope.get("skipped"):
        lines.append(f"Skipped files {scope['skipped']}")
    if report.get("export"):
        lines.append(f"Saved {report['export']}")
    for node in report.get("candidates", []):
        lines.append(f"  {location(node)}  --node-id {node['id']}")
    if report.get("status") == "node_not_found":
        lines.append("No exact match in this revision. Check spelling, path and index scope.")
    if report.get("seed_ids"):
        paths = [p for p in report["paths"] if p["evidence"] != "structure"]
        paths.sort(key=lambda p: (p["evidence"] != "static", p["distance"], p["path"], p["node_id"]))
        lines.append(
            f"{len(report['seed_ids'])} starting nodes, {len(paths)} dependent paths, "
            f"{len(report['review_files'])} files to review"
        )
        for path in paths[:limit]:
            chain = label(path["node_ids"][0])
            for key, rel, line in zip(path["node_ids"][1:], path["relations"], path["reference_lines"], strict=True):
                chain += f" <-[{rel}{' @' + str(line) if line else ''}]- {label(key)}"
            lines.append(f"  {path['evidence']}  {location(path)}  {chain}")
        if len(paths) > limit:
            lines.append(f"  {len(paths) - limit} more paths in JSON")
        if not paths:
            lines.append("No dependent found in this graph. Runtime effects remain possible.")
        tests = report["test_candidates"]
        if tests:
            lines.append("Tests to inspect (not executed)")
            lines.extend(f"  {location(t)}  {t['reason']}" for t in tests[:limit])
    for node_id, history in report.get("history", {}).items():
        lines.append(f"Git leads for {label(node_id)} (verify intent in Knowledge)")
        for c in history["commits"]:
            lines.append(f"  {c['date']}  {c['commit'][:12]}  {c['basis']}  {', '.join(c['references'])}")
        lines.extend("History: " + w for w in history["warnings"])
    change = report.get("changes", {})
    if change.get("unmatched_paths"):
        lines.append(f"Unmatched files {len(change['unmatched_paths'])}")
    if report.get("limits_reached"):
        lines.append("Limits reached: " + ", ".join(report["limits_reached"]))
    warnings = change.get("warnings", []) + report.get("warnings", [])
    lines.extend("Warning: " + w for w in warnings[:5])
    if len(warnings) > 5:
        lines.append("Additional warnings in JSON")
    return "\n".join("".join(ch if ch.isprintable() else "?" for ch in line) for line in lines)
