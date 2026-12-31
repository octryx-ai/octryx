"""Workflow routing, checks and proposals read shared facts from their owners, and approval keeps its closed cases."""

from __future__ import annotations

import uuid

import pytest

from app.models import Project, User
from app.services import work_item_lookup
from app.services.check_proposals.approver import may_approve
from app.services.work_item_analysis import seat_session
from app.services.workflow_routing import phased_start_jira
from app.tool_contracts.jira_issue_type import normalize_issue_type_args
from tests.guards._import_cycles import import_edges, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges

SERVICES = "app.services."
EDITED = tuple(SERVICES + name for name in (
    "workflow_routing", "work_item_analysis", "workflow_checks", "check_proposals", "work_item_lookup"))


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


def _modules_reached(index: ModuleIndex, package: str) -> set[str]:
    return {edge for module in index.app_modules if package_of(module) == SERVICES + package
            for edge in import_edges(index, module, module_level_only=False)}


def test_the_edited_packages_add_no_cyclic_edge(index):
    graph, _private = python_edges(index)
    known = set(BASELINE.read_text(encoding="utf-8").splitlines())
    added = {edge for edge in graph_debt(graph) if edge.split()[1] in EDITED and f"python {edge}" not in known}
    assert added == set()


def test_the_work_item_lookup_needs_the_models_only(index):
    assert {package_of(edge) for edge in _modules_reached(index, "work_item_lookup")} == {"app.models"}


def test_routing_finds_work_items_without_the_analysis(index):
    reached = {package_of(edge) for edge in _modules_reached(index, "workflow_routing")}
    assert SERVICES + "work_item_lookup" in reached
    assert SERVICES + "work_item_analysis" not in reached


def test_shared_facts_come_from_their_owner(index):
    proposals = _modules_reached(index, "check_proposals")
    assert SERVICES + "check_proposal_store.conventions" in proposals
    assert SERVICES + "repository_identity" in _modules_reached(index, "check_proposal_store")
    assert SERVICES + "repository_identity" in _modules_reached(index, "agent_checks")
    assert SERVICES + "repository_identity" not in proposals
    assert not {edge for edge in proposals if edge.startswith((
        SERVICES + "workflow_runs.platform", SERVICES + "knowledge.access", SERVICES + "knowledge.ledger"))}
    assert SERVICES + "workflow_runs.review.verdict" not in _modules_reached(index, "workflow_checks")


def test_a_pinned_analysis_session_is_read_back_by_the_lookup():
    from app.models import Session, WorkItem

    session = Session(metadata_={"kept": 1})
    assert work_item_lookup.pinned_item_id(session) is None
    seat_session.pin_session(session, WorkItem(id="item-1"))
    assert work_item_lookup.pinned_item_id(session) == "item-1" and session.metadata_["kept"] == 1


@pytest.mark.parametrize("label", ["Epic", "Task", "Bug"])
def test_the_confirmed_jira_fields_are_already_canonical(label):
    fields = phased_start_jira._fields({"project_key": "OCX", "summary": "A title", "issue_type": label}, "Text")
    assert normalize_issue_type_args(fields) == (fields, None)


async def test_only_an_active_workspace_named_by_its_canonical_id_has_approvers(db):
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

    workspace_id = await seed_workspace(db)
    owner = await db.get(User, await seed_member(db, workspace_id=workspace_id, role="owner"))
    await db.commit()

    assert await may_approve(db, owner, workspace_id) is True
    assert await may_approve(db, owner, workspace_id.upper()) is True
    for other in (f"{{{workspace_id}}}", f"urn:uuid:{workspace_id}", workspace_id.replace("-", ""),
                  f" {workspace_id}", "", "not-a-uuid", None, str(uuid.uuid4())):
        assert await may_approve(db, owner, other) is False, other

    (await db.get(Project, workspace_id)).is_active = False
    await db.commit()
    assert await may_approve(db, owner, workspace_id) is False
