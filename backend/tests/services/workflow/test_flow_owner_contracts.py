"""Flows, definition writes and tool judges ask the owner of a rule, never the package that happens to use it too."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.models import Task
from app.models.project.task import WORKFLOW_RUN_BINDING
from app.services.admin.task.dispatch_binding import require_dispatch
from app.services.flows import store
from tests.guards._import_cycles import import_edges, import_time_cycles, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources

SERVER = {"kind": "server"}


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


@pytest.mark.parametrize(("source", "target"), [
    ("app.services.flows", "app.services.admin"),
    ("app.services.flows", "app.services.inbound_alerts"),
    ("app.services.flows", "app.services.model_gateway"),
    ("app.services.flows", "app.services.pr_review_bot"),
    ("app.services.agent_definition_authoring", "app.services.agent_definition_revisions"),
    ("app.services.agent_definition_validation_steps", "app.tools"),
    ("app.services.agent_tools_deny", "app.services.agent_gateway"),
    ("app.services.agent_tools_deny", "app.services.workflow_runs"),
    ("app.services.ai_marking_tools", "app.services.workflow_runs"),
    ("app.services.security_analyzer", "app.services.agent_gateway"),
    ("app.services.security_analyzer", "app.tools"),
])
def test_the_edge_is_gone(index: ModuleIndex, source: str, target: str) -> None:
    own = [module for module in index.app_modules if package_of(module) == source]
    assert own
    assert target not in {package_of(edge) for module in own
                          for edge in import_edges(index, module, module_level_only=False)}


def test_no_load_cycle(index: ModuleIndex) -> None:
    assert import_time_cycles(index) == []


@pytest.mark.parametrize(("task_type", "config", "project_id"), [
    ("custom", {"prompt": "Run"}, "p"),
    ("agent_run", {"prompt": " "}, "p"),
    ("agent_run", {"prompt": "Run"}, "p"),
    ("agent_run", {"prompt": "Run", "workflow_run": {"workflow_key": "k", "runtime_target": SERVER}}, None),
])
async def test_a_flow_is_refused_exactly_like_any_workflow_bound_action(db, task_type, config, project_id) -> None:
    task = Task(name="Flow", task_type=task_type, config=config, project_id=project_id, owner_id="u")
    with pytest.raises(HTTPException) as own:
        await store._require_dispatchable(db, task)
    with pytest.raises(HTTPException) as admin:
        await require_dispatch(db, binding=WORKFLOW_RUN_BINDING, task_type=task_type, config=config, owner_id="u",
                               project_id=project_id, has_enabled_steps=False)
    assert (own.value.status_code, own.value.detail) == (admin.value.status_code, admin.value.detail)
    assert own.value.detail["field"] == "dispatch_binding"
