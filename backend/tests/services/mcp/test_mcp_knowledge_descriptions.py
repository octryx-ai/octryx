"""The description contract is exactly what the Knowledge MCP server registers, and needs no server to be read."""

import subprocess
import sys

from app.services.mcp_knowledge_descriptions import (
    BUILT_IN_DESCRIPTION_SUFFIXES,
    KNOWLEDGE_MCP_TOOL_NAMES,
    MCP_DESCRIPTIONS,
    knowledge_mcp_descriptions,
)
from app.services.mcp_knowledge_protocol import build_knowledge_mcp_server
from app.services.prompt_catalog.mcp_descriptions import mcp_description_key, mcp_description_specs
from app.services.work_role_model.tool_catalog import catalog_tool_names
from app.services.workflow_runs.octryx.device_tools import knowledge_mcp_tools
from app.tool_definitions import get_all_definitions
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import graph_debt, python_edges

PROTOCOL = "app.services.mcp_knowledge_protocol"
CONTRACT = "app.services.mcp_knowledge_descriptions"
CONTRIBUTIONS, REGISTRY = "app.services.provider_contributions", "app.connector_registry"


def _built_in() -> dict[str, str]:
    return {name: item["function"]["description"] for name, item in get_all_definitions().items()}


def test_contract_equals_the_registered_tools():
    served = build_knowledge_mcp_server().code_tool_descriptions()
    assert knowledge_mcp_descriptions(_built_in()) == served
    assert frozenset(served) == KNOWLEDGE_MCP_TOOL_NAMES
    assert not set(MCP_DESCRIPTIONS) & set(BUILT_IN_DESCRIPTION_SUFFIXES)


def test_prompt_catalog_seeds_every_registered_description():
    served = build_knowledge_mcp_server().code_tool_descriptions()
    assert {spec.key: spec.seed for spec in mcp_description_specs()} == {
        mcp_description_key(name): text for name, text in served.items()
    }


def test_role_catalog_and_device_phase_know_every_registered_tool():
    served = set(build_knowledge_mcp_server().own_tool_names())
    assert served <= set(catalog_tool_names())
    assert served <= knowledge_mcp_tools()


def test_only_the_http_composition_imports_the_server():
    graph, _private = python_edges(index_sources(app_sources()))
    assert {source for source, targets in graph.items() if PROTOCOL in targets} == {"app.http_setup"}
    # It reads the installed providers' texts through the discovery alone, which reaches nothing else of the app.
    assert graph[CONTRACT] == {CONTRIBUTIONS, REGISTRY}
    assert graph[CONTRIBUTIONS] == {REGISTRY} and graph[REGISTRY] == set()
    cyclic = {name for item in graph_debt(graph) for name in item.removeprefix("cycle ").split(" -> ")}
    assert not cyclic & {PROTOCOL, CONTRACT}


def test_reading_the_consumers_does_not_load_the_server():
    code = (
        "import sys\n"
        "from app.services.prompt_catalog.mcp_descriptions import mcp_description_specs\n"
        "from app.services.work_role_model.tool_catalog import catalog_tool_names\n"
        "from app.services.workflow_runs.octryx.device_tools import knowledge_mcp_tools\n"
        "assert mcp_description_specs() and catalog_tool_names() and knowledge_mcp_tools()\n"
        "assert 'app.services.mcp_knowledge_protocol' not in sys.modules\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
