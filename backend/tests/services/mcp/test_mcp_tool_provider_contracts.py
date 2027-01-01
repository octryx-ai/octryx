"""The MCP tools use the public contracts of the tool and Secure Work packages, and those contracts keep their scope."""

from __future__ import annotations

import subprocess
import sys
import uuid
from types import SimpleNamespace

import pytest

from app.models import Project, WorkItem, WorkItemChangeUnit
from app.services.knowledge.code.codebase import Codebase
from app.services.secure_work.coding.execution_scope import selected_change_units
from app.services.secure_work.platform_items import open_platform_twin
from app.tool_definitions import get_tool_definition_metadata
from app.tools.jira_impl import read_tools
from app.tools.knowledge_evidence.code_impact_answer import MAX_LOCATIONS_SHOWN, code_impact_answer
from app.tools.runtime_impl import web_tools
from tests.guards._import_graph import app_sources, index_sources
from tests.guards._support import REPO_ROOT
from tests.guards.module_boundaries import python_edges
from tests.tools.jira_impl.test_jira_task_list_governance import _operator

MCP_MODULES = (
    "mcp_code_impact", "mcp_connector_tools", "mcp_extra_scope", "mcp_rest_tools",
    "mcp_run_work_item", "mcp_web_tools",
)


def test_the_mcp_tools_reach_no_private_part_of_tools_or_secure_work():
    owned = tuple(f"app/services/{name}.py" for name in MCP_MODULES) + ("app/connector_packs/jira/release_read.py",)
    providers = ("app/tools/", "app/services/secure_work/")
    index = index_sources({path: text for path, text in app_sources().items()
                           if path in owned or path.startswith(providers) or "/runtime/tools/" in path or "/runtime/services/secure_work/" in path})
    _, private = python_edges(index)
    assert {f"app.services.{name}" for name in MCP_MODULES} <= set(index.trees)
    assert "app.connector_packs.jira.release_read" in index.trees
    assert not [edge for edge in private if edge.startswith(("private app.services.mcp_", "private app.connector_packs."))]


@pytest.mark.parametrize("module", [
    "app.tools.jira_impl.read_tools", "app.tools.runtime_impl.web_tools",
    "app.tools.knowledge_evidence.code_impact_answer", "app.services.mcp_connector_tools",
    "app.services.mcp_web_tools", "app.services.mcp_code_impact",
])
def test_each_contract_loads_first_in_a_fresh_interpreter(module):
    loaded = subprocess.run([sys.executable, "-c", f"import {module}"], cwd=REPO_ROOT / "backend",
                            capture_output=True, text=True, timeout=60)
    assert loaded.returncode == 0, loaded.stderr


def test_the_offered_tools_only_read():
    offered = [getattr(module, name) for module in (read_tools, web_tools) for name in module.__all__]
    assert {tool.name for tool in offered} == {"get_jira_ticket", "search_jira_tickets", "web_fetch", "web_search"}
    assert all(not get_tool_definition_metadata(tool.name).mutates_state for tool in offered)


async def _item(db, project: Project, **fields) -> WorkItem:
    values = {"source_type": "platform", "source_status": "open", "issue_type": "task", "title": "Same title", **fields}
    item = WorkItem(project_id=project.id, source_key=f"T-{uuid.uuid4().hex[:8]}", **values)
    db.add(item)
    await db.flush()
    return item


async def _project(db) -> Project:
    project = Project(name=f"contract-{uuid.uuid4().hex[:6]}", config={})
    db.add(project)
    await db.flush()
    return project


async def test_an_open_twin_is_found_only_in_its_own_workspace_type_and_epic(db):
    own, other = await _project(db), await _project(db)
    await _item(db, other)
    await _item(db, own, source_status="closed")
    await _item(db, own, source_type="jira", source_instance="j")
    await _item(db, own, epic_key="EPIC-1")
    assert await open_platform_twin(db, project_id=own.id, title="Same title") is None
    twin = await _item(db, own)
    found = await open_platform_twin(db, project_id=own.id, title=" Same title ", issue_type=None, epic_key=None)
    assert found is not None and found.id == twin.id
    assert await open_platform_twin(db, project_id=own.id, title="Same title", issue_type="bug") is None
    assert await open_platform_twin(db, project_id=own.id, title="  ") is None


async def test_the_unit_selection_never_leaves_the_item_or_takes_a_superseded_unit(db):
    project, creator = await _project(db), await _operator(db)
    item, foreign_item = await _item(db, project), await _item(db, project, title="Other")

    async def unit(owner: WorkItem, name: str, order: int, status: str = "planned") -> str:
        row = WorkItemChangeUnit(work_item_id=owner.id, repository_name=name, branch_name=f"feature/{name}",
                                 dependency_order=order, status=status, created_by=creator.id)
        db.add(row)
        await db.flush()
        return row.id

    second, first = await unit(item, "second", 2), await unit(item, "first", 1)
    superseded = await unit(item, "old", 0, status="superseded")
    foreign = await unit(foreign_item, "foreign", 0)
    assert [row.id for row in await selected_change_units(db, item, None)] == [first, second]
    assert [row.id for row in await selected_change_units(db, item, [second, superseded, foreign])] == [second]
    assert await selected_change_units(db, item, [superseded, foreign]) == []


def test_the_code_impact_answer_cites_and_bounds_its_locations():
    locations = tuple(SimpleNamespace(path="pom.xml", line=line, value="x") for line in range(MAX_LOCATIONS_SHOWN + 2))
    fact = SimpleNamespace(relation="REMOVED", fact="x is gone", version="4.0",
                           citation=SimpleNamespace(source_title="Guide", source_url="https://example.org/guide",
                                                    section_path=()))
    result = SimpleNamespace(
        state="ok", product="p", from_version=None, to_version="4.0", commit=None, facts_workspace_id="w",
        elements_scanned=10, facts_considered=1, items=(SimpleNamespace(fact=fact, reason="match", locations=locations),),
    )
    scope = SimpleNamespace(primary=SimpleNamespace(project_id="w"), name_of=lambda _id: "Own")
    answer = code_impact_answer(result, scope=scope, codebase=Codebase("client_files", None))
    (entry,) = answer["impact"]
    assert (len(entry["at"]), entry["more_locations"]) == (MAX_LOCATIONS_SHOWN, 2)
    assert answer["facts_workspace"] == "Own" and "links" not in entry and "repository" not in answer
