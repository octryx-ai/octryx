"""Workflow runs take metrics, glossary words, tool names and digests from their owners, not from packages reading runs."""

from __future__ import annotations

import hashlib

from app.services.workflow_runs import designer_catalog
from app.services.workflow_runs.documentation.confluence_v2_storage import storage_digest
from app.tool_contracts.connector_ownership import SERVICE_ONLY_TOOLS
from app.tools.registry import TOOL_REGISTRY
from tests.guards._import_cycles import import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

RUNS = "app.services.workflow_runs"
REMOVED = {f"app.services.{name}" for name in (
    "attention", "observability", "session_transcripts", "work_item_analysis", "workflow_routing",
    "workspace_integrations", "workspace_settings")}
REMOVED.update({"app.tools", "app.services.pr_review_bot"})


def test_removed_package_edges_of_runs_stay_removed() -> None:
    index = index_sources(app_sources())
    targets = {module: {package_of(edge) for edge in import_edges(index, module, module_level_only=False)}
               for module in index.app_modules if package_of(module) == RUNS}
    assert [(module, sorted(found & REMOVED)) for module, found in targets.items() if found & REMOVED] == []


def test_the_designer_offers_exactly_the_registered_tools_an_agent_may_get() -> None:
    assert designer_catalog._tools() == sorted(TOOL_REGISTRY.keys() - SERVICE_ONLY_TOOLS)


def test_the_publication_hash_stays_the_plain_hash_of_the_storage_body() -> None:
    body = "<p>Grüezi</p>"
    assert storage_digest(body).removeprefix("sha256:") == hashlib.sha256(body.encode("utf-8")).hexdigest()
