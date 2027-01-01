"""The web routers reach the services only through public modules and names, and those load on their own."""

from __future__ import annotations

import subprocess
import sys

import pytest

from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

ROUTERS = "private app.web.routers."
# Loaded in a fresh interpreter each: an import cycle shows only when the module is the first one in.
PUBLIC_OWNERS = (
    "app.services.admin.connector.channel_lifecycle",
    "app.services.admin.connector.channel_views",
    "app.services.admin.connector.connector_tool_catalog",
    "app.services.admin.engineering_knowledge.knowledge_federation",
    "app.services.admin.engineering_knowledge.knowledge_graph_review",
    "app.services.admin.engineering_knowledge.knowledge_pack_versions",
    "app.services.admin.engineering_knowledge.knowledge_packs",
    "app.services.admin.governance.agent_builder_meta",
    "app.services.admin.governance.user_directory",
    "app.services.admin.panel.speech_settings",
    "app.services.admin.panel.usage_statistics",
    "app.services.admin.provider.provider_model_edit",
    "app.services.admin.task.task_authoring",
    "app.services.admin.task.task_run_control",
    "app.services.admin.task.task_structure",
    "app.services.speaker.enrollment_overview",
    "app.services.teams_calling.live_calls",
    "app.web.call_monitor",
    "app.web.chat.task_generation",
)


def test_no_router_reaches_a_private_module_or_name_of_another_package():
    _graph, private = python_edges(index_sources(app_sources()))
    assert sorted(edge for edge in private if edge.startswith(ROUTERS)) == []


@pytest.mark.parametrize("batch", range(5))
def test_each_public_owner_loads_first(batch):
    probes = {module: subprocess.Popen([sys.executable, "-c", f"import {module}"], stderr=subprocess.PIPE, text=True)
              for module in PUBLIC_OWNERS[batch::5]}
    failed = {module: error[-600:] for module, probe in probes.items()
              for error in [probe.communicate()[1]] if probe.returncode}
    assert failed == {}
