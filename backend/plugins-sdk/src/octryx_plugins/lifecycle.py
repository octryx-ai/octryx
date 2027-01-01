"""Plan an upgrade or rollback from the contributions owned by an installation."""

from collections.abc import Iterable


def contribution_changes(current: Iterable[tuple[str, str]],
                         proposed: Iterable[tuple[str, str]]) -> dict[str, list[dict[str, str]]]:
    """Keep package order for additions and retained entries, and sort removals."""
    installed, requested = set(current), list(proposed)

    def listed(keys: Iterable[tuple[str, str]]) -> list[dict[str, str]]:
        return [{"kind": kind, "key": key} for kind, key in keys]

    return {"added": listed(key for key in requested if key not in installed),
            "kept": listed(key for key in requested if key in installed),
            "dropped": listed(sorted(installed.difference(requested)))}


__all__ = ["contribution_changes"]
