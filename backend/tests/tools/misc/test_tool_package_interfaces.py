"""These tools reach the Knowledge scope and Jira arguments through the owning package, not its private modules."""

import pytest

from tests.guards._import_graph import app_sources, index_sources
from tests.guards._private_imports import private_references


@pytest.fixture(scope="module")
def tools_index():
    sources = {}
    for path, text in app_sources().items():
        if path.startswith("app/connector_packs/") and "/runtime/tools/" in path:
            path = "app/tools/" + path.split("/runtime/tools/", 1)[1]
        if path.startswith("app/tools/"):
            assert path not in sources, f"Multiple owners for {path}"
            sources[path] = text
    return index_sources(sources)


@pytest.mark.parametrize("module", [
    "app.tools.jira_release_status",
    "app.tools.knowledge_evidence.confluence_updates",
    "app.tools.knowledge_impl._knowledge_retrieve",
    "app.tools.knowledge_memory.recall",
    "app.tools.knowledge_memory.remember",
    "app.tools.write_plan_tool",
])
def test_tool_uses_only_public_interfaces_of_other_tool_packages(tools_index, module):
    assert private_references(tools_index, module) == set()
