"""The catalog reads and saves an assignment through the loader its caller hands in, and never imports that caller."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import Project
from app.services.skill_assignment_service import load_project_with_policy
from app.services.skill_catalog.assignment import assignment_view, save_assignment
from app.services.skill_catalog.errors import SkillCatalogError
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges
from tests.policy_engine_support import make_user

CATALOG, ASSIGNMENT = "app.services.skill_catalog", "app.services.skill_assignment_service"
PAYLOAD = {"mode": "none"}


class _Loader:
    def __init__(self) -> None:
        self.loaded: list[str] = []

    async def __call__(self, db, *, project_id: str) -> Project:
        self.loaded.append(project_id)
        return await load_project_with_policy(db, project_id=project_id)


@pytest.mark.asyncio
async def test_view_and_save_use_the_given_loader_and_refuse_before_loading(db):
    actor = await make_user(db, admin=True)
    project_id = (await db.execute(select(Project.id).where(Project.name == "acme-orders"))).scalar_one()
    load = _Loader()
    with pytest.raises(SkillCatalogError) as refused:
        await save_assignment(db, project_id, PAYLOAD, if_match=None, actor_id=actor, load_project=load)
    assert refused.value.code == "skill_assignment_if_match_required" and load.loaded == []

    view = await assignment_view(db, project_id, load_project=load)
    saved = await save_assignment(db, project_id, PAYLOAD, if_match=view["digest"], actor_id=actor,
                                  load_project=load)
    assert load.loaded == [project_id] * 3  # the view, the save, and the view the save answers with
    assert saved["policy"]["mode"] == "none" and saved["digest"] != view["digest"]


def test_the_catalog_no_longer_imports_the_assignment_service_and_no_skill_edge_is_new():
    graph, _private = python_edges(index_sources(app_sources()))
    assert CATALOG in graph[ASSIGNMENT] and ASSIGNMENT not in graph[CATALOG]
    known = set(BASELINE.read_text().splitlines())
    skill_edges = {f"python {edge}" for edge in graph_debt(graph) if ".skill_" in edge or "app.api" in edge}
    assert sorted(skill_edges - known) == []
