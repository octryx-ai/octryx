"""A repeated parse keeps the revision id but replaces its spans: the structured graph must follow the new spans."""

from __future__ import annotations

import dataclasses

from sqlalchemy import func, select

from app.models.project.knowledge_evidence import KnowledgeEvidenceSpan
from app.models.project.knowledge_structured import (
    KnowledgeStructuredBuild,
    KnowledgeStructuredEdge,
    KnowledgeStructuredExtraction,
    KnowledgeStructuredNode,
)
from app.services.knowledge.ingestion.parser_port import TaskStatus
from app.services.knowledge.projection.span_replacement import remove_replaced_spans
from app.services.knowledge.structured import build_slice as build_slice_module
from app.services.knowledge.structured.build import claim_next_build, request_build
from app.services.knowledge.structured.build_slice import run_build_slice
from app.services.knowledge.structured.build_states import (
    STATE_COMPLETED,
    STATE_PENDING,
    TRIGGER_MANUAL,
    TRIGGER_SOURCE_SYNC,
)
from app.services.knowledge.structured.layers import layer_specs
from tests.services.knowledge.structured.structured_graph_support import SERVER_MANUAL, seed_parsed_revision
from tests.services.knowledge.test_partial_parse_reprocessing import COMPLETE, PARTIAL, World, _partly_parsed

WORKER = "projection:test-reparse"
FACT_MODELS = (KnowledgeStructuredNode, KnowledgeStructuredEdge, KnowledgeStructuredExtraction)


async def _facts(db, revision_id: str) -> tuple[int, ...]:
    counts = []
    for model in FACT_MODELS:
        statement = select(func.count()).select_from(model).where(model.revision_id == revision_id)
        counts.append(int((await db.execute(statement)).scalar_one()))
    return tuple(counts)


async def _run_claimed(db, build_id: str) -> None:
    assert await claim_next_build(db, worker_id=WORKER) == build_id
    assert await run_build_slice(db, runtime=None, build_id=build_id, worker_id=WORKER) == STATE_COMPLETED


async def _build_graph(world: World, layers: tuple[str, ...] = ("manual",)) -> None:
    build = await request_build(
        world.db, project_id=world.authorized.project_id, layers=list(layers), trigger=TRIGGER_MANUAL
    )
    await _run_claimed(world.db, build.id)


async def _pending(world: World) -> list[tuple]:
    rows = await world.db.execute(
        select(KnowledgeStructuredBuild.id, KnowledgeStructuredBuild.trigger, KnowledgeStructuredBuild.layers).where(
            KnowledgeStructuredBuild.project_id == world.authorized.project_id,
            KnowledgeStructuredBuild.state == STATE_PENDING,
        )
    )
    return [tuple(row) for row in rows.all()]


async def _replace_spans(world: World) -> None:
    await world.requeue()
    await world.step()  # submitted
    assert (await world.step()).failure is None


async def _cited_ordinals(db, revision_id: str) -> set[int]:
    nodes = await db.execute(
        select(KnowledgeStructuredNode.span_ordinal).where(
            KnowledgeStructuredNode.revision_id == revision_id, KnowledgeStructuredNode.span_ordinal.is_not(None)
        )
    )
    edges = await db.execute(
        select(KnowledgeStructuredEdge.citations).where(KnowledgeStructuredEdge.revision_id == revision_id)
    )
    return set(nodes.scalars()) | {cite[1] for citations in edges.scalars() for cite in citations}


def _linkage(project_id: str, key: str, *, source: str, target: str, citations: list) -> KnowledgeStructuredEdge:
    return KnowledgeStructuredEdge(
        project_id=project_id, revision_id=None, profile="structured-v4", layer="manual", edge_type="similar_to",
        edge_key=key, source_id=source, target_id=target, properties={}, citations=citations,
    )


async def test_replaced_spans_take_their_facts_along_and_leave_other_facts_alone(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[COMPLETE])
    project_id = world.authorized.project_id
    _, other = await seed_parsed_revision(
        db, project_id, source_key="demo-shop-server-guide", title="Demo Shop Server Guide", spans=SERVER_MANUAL
    )
    await _build_graph(world)
    other_facts = await _facts(db, other)
    original = await _facts(db, world.revision_id)
    assert all(original[index] for index in (0, 2)) and all(other_facts)
    node = (await db.execute(
        select(KnowledgeStructuredNode.node_id).where(KnowledgeStructuredNode.revision_id == world.revision_id).limit(1)
    )).scalar_one()
    db.add_all([
        _linkage(project_id, "by-citation", source="x", target="y", citations=[[world.revision_id, 1, None]]),
        _linkage(project_id, "by-endpoint", source=node, target="y", citations=[[other, 1, None]]),
        _linkage(project_id, "unrelated", source="x", target="y", citations=[[other, 1, None]]),
    ])
    await db.commit()

    await _replace_spans(world)

    assert await _facts(db, world.revision_id) == (0, 0, 0)
    assert await _facts(db, other) == other_facts
    linkage = await db.execute(
        select(KnowledgeStructuredEdge.edge_key).where(KnowledgeStructuredEdge.revision_id.is_(None))
    )
    assert set(linkage.scalars()) == {"unrelated"}
    assert await _pending(world) == [], "no rebuild before the new spans are served"


async def test_the_rebuild_is_requested_with_the_served_revision_and_reads_only_new_spans(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[COMPLETE])
    await _build_graph(world)
    before = await _cited_ordinals(db, world.revision_id)
    assert before

    await world.requeue()
    await world.drain()

    pending = await _pending(world)
    assert [row[1:] for row in pending] == [(TRIGGER_SOURCE_SYNC, ["manual"])]
    await _run_claimed(db, pending[0][0])
    cited = await _cited_ordinals(db, world.revision_id)
    assert cited and not cited & before
    assert cited <= {ordinal for ordinal, *_ in await world.spans()}


async def test_a_pending_manual_layer_build_is_reused(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[COMPLETE])
    await _build_graph(world)
    await _replace_spans(world)
    waiting = await request_build(
        db, project_id=world.authorized.project_id, layers=["manual"], trigger=TRIGGER_MANUAL
    )
    waiting_id = waiting.id
    await world.drain()
    assert [row[0] for row in await _pending(world)] == [waiting_id]


async def test_a_workspace_without_a_manual_layer_gets_no_build(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[COMPLETE])
    await _build_graph(world, layers=("operations",))
    await world.requeue()
    await world.drain()
    assert await _pending(world) == []


async def test_a_repeat_that_is_partial_again_keeps_the_facts(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[PARTIAL])
    await _build_graph(world)
    facts = await _facts(db, world.revision_id)
    await world.requeue()
    await world.drain()
    assert facts[0] and await _facts(db, world.revision_id) == facts
    assert await _pending(world) == []


async def test_a_rolled_back_replacement_keeps_spans_and_facts_together(db):
    world = await _partly_parsed(db, polls=[], results=[])
    await _build_graph(world)
    spans, facts = await world.spans(), await _facts(db, world.revision_id)
    assert await remove_replaced_spans(db, world.authorized.project_id, world.revision_id) == spans[-1][0]
    assert await _facts(db, world.revision_id) == (0, 0, 0)
    await db.rollback()
    assert facts[0] and await _facts(db, world.revision_id) == facts
    assert await world.spans() == spans


async def test_a_running_build_never_writes_facts_of_spans_replaced_under_it(db, monkeypatch):
    world = await _partly_parsed(db, polls=[], results=[])
    project_id, revision_id = world.authorized.project_id, world.revision_id
    specs = layer_specs()
    manual = specs["manual"]

    async def extract_then_lose_the_spans(context, candidate):
        extracted = await manual.extract(context, candidate)
        assert extracted[1].nodes, "the extraction read the spans before they went away"
        await remove_replaced_spans(context.db, project_id, revision_id)
        return extracted

    raced = {**specs, "manual": dataclasses.replace(manual, extract=extract_then_lose_the_spans)}
    monkeypatch.setattr(build_slice_module, "layer_specs", lambda: raced)
    build = await request_build(db, project_id=project_id, layers=["manual"], trigger=TRIGGER_MANUAL)
    await _run_claimed(db, build.id)

    remaining = select(func.count()).select_from(KnowledgeEvidenceSpan).where(
        KnowledgeEvidenceSpan.revision_id == revision_id
    )
    assert (await db.execute(remaining)).scalar_one() == 0
    assert await _facts(db, revision_id) == (0, 0, 0)
    await db.refresh(build)
    layer = build.report["layers"]["manual"]
    assert layer["extracted"] == 0 and layer["warnings"] == {"spans_replaced": 1}
