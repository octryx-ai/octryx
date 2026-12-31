"""Match reviewed historical files by exact commit, independently of the current dependency graph."""

from __future__ import annotations

from collections.abc import Mapping

from .change_evidence import history_insights
from .change_impact import Location
from .git_objects import COMMIT_ID
from .lineage import CHECK_CODES
from .revision_evidence import CommitIndex


def historical_insights(records: Mapping[Location, list[dict]], universe: CommitIndex | None = None) -> list[dict]:
    """Only join a pin to an unambiguous commit in the reviewed set. Never infer a historical edge from HEAD."""
    matches = {}
    for location, rows in sorted(records.items()):
        revision = location[1]
        if not COMMIT_ID.fullmatch(revision):
            continue
        for row in rows:
            if row.get("commit") == revision and row.get("basis") in ("first_parent", "file_history"):
                matches[location] = row
                if row["basis"] == "first_parent":
                    break
    index = CommitIndex(pin for row in matches.values() for pin in row.get("pins", ()))
    for repo, commit, path in matches:
        index.add(repo, commit, path)
    results = []
    for location, row in matches.items():
        repo, commit, path = location
        base = dict(repository=repo, path=path, revision=commit)
        results.extend(history_insights(location, [{"commit": commit, "references": row.get("references", [])}]))
        checks = set(row.get("checks", ())).intersection(CHECK_CODES)
        for pin in row.get("pins", ()):
            _, match = index.resolve(pin)
            if not match or match.repository == repo:
                continue
            if universe is not None:
                _, unique = universe.resolve(pin)
                if unique is None or (unique.repository, unique.commit) != (match.repository, match.commit):
                    continue
            checks.add("deployment_pin")
            for target in sorted(match.files)[:50]:
                results.append(dict(base, kind="revision_link", code="historical_pin", commit=match.commit,
                                    related_repository=match.repository, related_path=target))
        results.extend(dict(base, kind="check", code=code) for code in sorted(checks))
    return results


__all__ = ["historical_insights"]
