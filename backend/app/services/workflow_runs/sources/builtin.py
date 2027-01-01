"""Compose workflow sources from installed packages."""

from app.connector_registry import providers, resolve

from .contract import register_source, register_source_family
from .octryx import octryx_items
from .trigger import LISTS, TITLE, TRIGGER_SOURCE, trigger_items


def register_builtin_sources() -> None:
    from . import plugin

    register_source_family(plugin.PREFIX, plugin.source_of)
    for spec in providers().values():
        if spec.workflow_sources:
            resolve(spec.workflow_sources)(register_source)
    register_source("octryx", octryx_items, title="Octryx: runs, Work items, Epics, checks, handovers",
                    lists="this Workspace's workflow runs that finished, failed or wait, Work items that changed, "
                          "Epic progress, pull requests whose build failed, handovers nobody took")
    register_source(TRIGGER_SOURCE, trigger_items, title=TITLE, lists=LISTS, query_fields=frozenset({"limit"}))


__all__ = ["register_builtin_sources"]
