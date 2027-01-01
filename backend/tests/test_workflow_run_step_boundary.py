"""A transition guard bounds further moves, not activation of the final allowed node."""

import pytest

from app.services.workflow_runs import engine
from tests.scripted_pool_support import scripted_pool  # noqa: F401
from tests.test_workflow_run_platform_actions import _run
from tests.test_workflow_run_watch import _watching

pytestmark = pytest.mark.usefixtures("scripted_pool")


async def test_last_allowed_transition_can_finish(db, monkeypatch):
    monkeypatch.setattr(engine, "MAX_TRANSITIONS_PER_STEP", 1)
    flow = {"execution_kind": "phased", "nodes": [
        {"id": "start", "type": "start"},
        {"id": "end", "type": "outcome", "config": {"outcome": "done"}}],
        "edges": [{"id": "go", "source_node_id": "start", "target_node_id": "end"}]}
    run = await _run(db, flow)
    assert (run.status, run.outcome) == ("completed", "done")


async def test_last_allowed_transition_can_wait_and_resume(db, monkeypatch):
    monkeypatch.setattr(engine, "MAX_TRANSITIONS_PER_STEP", 1)
    run = await _run(db, _watching(["ci.succeeded"], open_pr=False, advance="auto"))
    assert (run.status, run.current_node_id) == ("waiting", "watch")
    await engine.resolve_current_node(db, run, "ci.succeeded", actor_id=None)
    assert (run.status, run.outcome) == ("completed", "done")


def test_loop_ids_must_not_collide_with_another_exit():
    from app.services.flow_definitions import validate_flow_definition
    from tests.phased_workflow_fixtures import phased_definition

    definition = phased_definition()
    definition["edges"][2]["id"] = "rework"
    errors = validate_flow_definition(definition)["errors"]
    assert any(error["code"] == "duplicate_edge_id" and error["edge_id"] == "rework" for error in errors)


@pytest.mark.parametrize("edge_id", ["e3", "rework"])
async def test_resuming_never_takes_a_forward_or_ambiguous_exit(db, monkeypatch, edge_id):
    from unittest.mock import AsyncMock

    from app.services.workflow_runs.graph import parse_phased_definition
    from tests.phased_workflow_fixtures import phased_definition

    run = await _run(db, _watching(["ci.succeeded"], open_pr=False, advance="auto"))
    graph = parse_phased_definition(phased_definition())
    if edge_id == "rework":
        graph.edges.append(graph.edges[-1])
    run.status, run.current_node_id = "paused", "verify"
    monkeypatch.setattr(engine, "graph_for_run", AsyncMock(return_value=graph))
    take = AsyncMock(return_value=None)
    monkeypatch.setattr(engine, "_take", take)
    await engine.take_pending_edge(db, run, edge_id, actor_id=None)
    take.assert_not_awaited()
    assert run.status == "failed"
