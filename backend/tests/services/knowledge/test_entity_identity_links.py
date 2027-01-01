"""Entity identity: a shared name stays weak evidence, and every link has an origin and can be undone."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import KnowledgeGraphEdge, KnowledgeGraphNode, KnowledgeMergeProposal
from app.services.knowledge_graph import (
    decide_merge_proposal,
    extract_graph_from_text,
    merge_nodes,
    resolve_node_by_alias,
    upsert_edge,
    upsert_node,
)
from app.services.knowledge_graph.extractors import ingest_person_from_source, ingest_repository_record
from app.services.knowledge_graph.identity import ORIGIN_AUTOMATIC, IdentityLinkError, undo_identity_link
from tests.knowledge_evidence_seed_support import seed_workspace

pytestmark = pytest.mark.asyncio


async def _node(db, project_id, name, node_type="document", **fields):
    return await upsert_node(
        db, project_id=project_id, node_type=node_type, node_key=fields.pop("node_key", f"{node_type}-{name}"),
        display_name=name, embed=False, resolve_by_alias=False, **fields,
    )


async def _authored(db, project_id, person, document, source_ref):
    return await upsert_edge(
        db, project_id=project_id, edge_type="authored", source_node_id=person.id, target_node_id=document.id,
        source_refs=[source_ref], embed=False,
    )


async def _refs_by_target(db, person):
    rows = await db.execute(select(KnowledgeGraphEdge).where(KnowledgeGraphEdge.source_node_id == person.id))
    return {edge.target_node_id: list(edge.source_refs) for edge in rows.scalars().all()}


async def _split_person(db, project_id):
    first = await _node(db, project_id, "Robin Sample", "person", source_refs=["src:first"])
    second = await _node(db, project_id, "robin1", "person", source_refs=["src:second"])
    first.created_at = second.created_at - timedelta(minutes=1)
    await db.flush()
    record = {"display_name": "Robin Sample", "username": "robin1", "email": "robin1@example.com"}
    return first, second, record


async def test_same_name_with_different_accounts_stays_two_people(db):
    project_id = await seed_workspace(db)

    async def ingest(source_ref, **person):
        return await ingest_person_from_source(db, project_id=project_id, person=person, source_ref=source_ref)

    first = await ingest("a:1", display_name="Jo Doe", email="jo@example.com")
    second = await ingest("b:1", display_name="Jo Doe", email="jo.doe@example.org")
    assert first.id != second.id and {first.status, second.status} == {"active"}
    assert (await ingest("a:2", display_name="Jo Doe", email="jo@example.com")).id == first.id
    assert (await ingest("b:2", display_name="Jo Doe", email="jo.doe@example.org")).id == second.id
    assert "b:1" not in first.source_refs and "a:1" not in second.source_refs
    # A bare name could be either of them: it is attributed to neither, and always to the same node.
    unknown = await ingest("c:1", display_name="Jo Doe")
    assert unknown.id not in {first.id, second.id}
    assert (await ingest("c:2", display_name="Jo Doe")).id == unknown.id


async def test_different_usernames_without_email_stay_separate(db):
    project_id = await seed_workspace(db)
    people = [
        await ingest_person_from_source(
            db, project_id=project_id, person={"display_name": "Jo Doe", "username": username}, source_ref=username
        )
        for username in ("jdoe", "jo77")
    ]
    assert people[0].id != people[1].id


async def test_undo_restores_both_identities_and_removes_derived_relations(db):
    project_id = await seed_workspace(db)
    first, second, record = await _split_person(db, project_id)
    shared, own, later, kept = [await _node(db, project_id, name) for name in ("shared", "own", "later", "kept")]
    await _authored(db, project_id, first, shared, "src:first")
    await _authored(db, project_id, second, shared, "src:second")
    await _authored(db, project_id, second, own, "src:second")

    linked = await ingest_person_from_source(db, project_id=project_id, person=record, source_ref="src:link")
    assert linked.id == first.id and second.status == "merged"
    journal = second.provenance["identity_link"]
    assert journal["origin"] == "automatic" and journal["evidence"]["source_ref"] == "src:link"
    assert (await _refs_by_target(db, first))[shared.id] == ["src:first", "src:second"]

    by_username = await ingest_person_from_source(
        db, project_id=project_id, person={"username": "robin1"}, source_ref="src:later")
    await _authored(db, project_id, by_username, later, "src:later")
    by_name = await ingest_person_from_source(
        db, project_id=project_id, person={"display_name": "Robin Sample"}, source_ref="src:kept")
    await _authored(db, project_id, by_name, kept, "src:kept")
    assert by_username.id == by_name.id == first.id

    result = await undo_identity_link(db, merged_node_id=second.id, project_id=project_id, reason="two people")
    assert result["restored_edges"] == 2 and result["reassigned_derived"] == 1
    assert await _refs_by_target(db, first) == {shared.id: ["src:first"], kept.id: ["src:kept"]}
    assert await _refs_by_target(db, second) == {
        shared.id: ["src:second"], own.id: ["src:second"], later.id: ["src:later"],
    }
    assert second.status == "active" and "merged_into" not in second.properties
    assert first.source_refs == ["src:first", "src:kept"] and "src:later" in second.source_refs
    for alias in ("robin1", "robin1@example.com"):
        assert (await resolve_node_by_alias(db, project_id=project_id, alias=alias)).id == second.id
    assert second.provenance["identity_history"][0]["undo_reason"] == "two people"


async def test_a_corrected_link_is_not_repeated_by_the_next_ingestion(db):
    project_id = await seed_workspace(db)
    first, second, record = await _split_person(db, project_id)
    await ingest_person_from_source(db, project_id=project_id, person=record, source_ref="src:link")
    await undo_identity_link(db, merged_node_id=second.id, project_id=project_id)
    again = await ingest_person_from_source(db, project_id=project_id, person=record, source_ref="src:link")
    assert again.id == second.id and first.status == second.status == "active"
    with pytest.raises(IdentityLinkError):
        await merge_nodes(db, keep_node_id=first.id, merge_node_id=second.id, origin="automatic")
    # A review may still decide otherwise.
    assert (await merge_nodes(db, keep_node_id=first.id, merge_node_id=second.id))["merged"] == second.id


async def test_undo_removes_relations_no_identity_can_claim_and_names_their_source(db):
    project_id = await seed_workspace(db)
    first, second, record = await _split_person(db, project_id)
    await ingest_person_from_source(db, project_id=project_id, person=record, source_ref="src:link")
    document = await _node(db, project_id, "both")
    for person in ({"username": "robin1"}, {"display_name": "Robin Sample"}):
        node = await ingest_person_from_source(db, project_id=project_id, person=person, source_ref="src:both")
    await _authored(db, project_id, node, document, "src:both")

    result = await undo_identity_link(db, merged_node_id=second.id, project_id=project_id)
    assert result["removed_derived"] == 1 and result["reingest_source_refs"] == ["src:both"]
    assert await _refs_by_target(db, first) == {} and await _refs_by_target(db, second) == {}


async def test_a_relation_between_the_two_identities_survives_link_and_undo(db):
    project_id = await seed_workspace(db)
    keep, merge = await _node(db, project_id, "keep"), await _node(db, project_id, "merge")
    edge = await upsert_edge(
        db, project_id=project_id, edge_type="mentions", source_node_id=merge.id, target_node_id=keep.id,
        description="cites", source_refs=["src:1"], embed=False,
    )
    edge_id = edge.id
    await merge_nodes(db, keep_node_id=keep.id, merge_node_id=merge.id)
    assert await db.get(KnowledgeGraphEdge, edge_id) is None
    await undo_identity_link(db, merged_node_id=merge.id, project_id=project_id)
    restored = await db.get(KnowledgeGraphEdge, edge_id)
    assert (restored.source_node_id, restored.target_node_id) == (merge.id, keep.id)
    assert restored.description == "cites" and restored.source_refs == ["src:1"]


async def test_links_stay_inside_one_workspace_and_between_active_nodes(db):
    project_id, other_id = await seed_workspace(db), await seed_workspace(db)
    own, twin = await _node(db, project_id, "own"), await _node(db, project_id, "twin")
    foreign, shared = await _node(db, other_id, "own"), await _node(db, None, f"global-{uuid.uuid4().hex}")
    for outside in (foreign, shared):
        with pytest.raises(IdentityLinkError):
            await merge_nodes(db, keep_node_id=own.id, merge_node_id=outside.id)
        assert outside.status == "active"

    await merge_nodes(db, keep_node_id=own.id, merge_node_id=twin.id)
    with pytest.raises(IdentityLinkError):
        await merge_nodes(db, keep_node_id=own.id, merge_node_id=twin.id)
    for wrong_scope in (other_id, None):
        with pytest.raises(IdentityLinkError, match="Unknown identity link"):
            await undo_identity_link(db, merged_node_id=twin.id, project_id=wrong_scope)
    assert twin.status == "merged"
    await undo_identity_link(db, merged_node_id=twin.id, project_id=project_id)
    with pytest.raises(IdentityLinkError):
        await undo_identity_link(db, merged_node_id=twin.id, project_id=project_id)


async def test_a_refused_approval_leaves_the_proposal_open_and_an_undone_one_is_reverted(db):
    project_id, other_id = await seed_workspace(db), await seed_workspace(db)
    own, twin = await _node(db, project_id, "own"), await _node(db, project_id, "twin")
    foreign = await _node(db, other_id, "own")
    refused = KnowledgeMergeProposal(project_id=project_id, keep_node_id=own.id, merge_node_id=foreign.id)
    approved = KnowledgeMergeProposal(project_id=project_id, keep_node_id=own.id, merge_node_id=twin.id)
    db.add_all([refused, approved])
    await db.flush()
    with pytest.raises(IdentityLinkError):
        await decide_merge_proposal(db, proposal_id=refused.id, approve=True, decided_by="reviewer")
    assert refused.status == "needs_review" and refused.decided_by is None

    await decide_merge_proposal(db, proposal_id=approved.id, approve=True, decided_by="reviewer")
    assert twin.provenance["identity_link"]["decided_by"] == "reviewer"
    await undo_identity_link(db, merged_node_id=twin.id, project_id=project_id)
    assert approved.status == "reverted"


async def test_repository_names_never_merge_different_types_without_review(db):
    project_id = await seed_workspace(db)
    service = await _node(db, project_id, "orders", "service")
    product = await _node(db, project_id, "GROUP/orders", "product")
    repository = await ingest_repository_record(db, project_id=project_id, record={"label": "GROUP/orders"})
    assert repository.node_type == "repository"
    assert service.status == product.status == "active"
    await ingest_repository_record(db, project_id=project_id, record={"label": "GROUP/orders"})
    rows = await db.execute(select(KnowledgeMergeProposal).where(KnowledgeMergeProposal.project_id == project_id))
    proposals = rows.scalars().all()
    assert len(proposals) == 2 and {p.merge_node_id for p in proposals} == {product.id, service.id}
    assert all(p.keep_node_id == repository.id and p.status == "needs_review" for p in proposals)
    assert service.status == product.status == "active"


async def test_repositories_of_two_groups_with_one_short_name_stay_separate(db):
    project_id = await seed_workspace(db)
    first = await ingest_repository_record(db, project_id=project_id, record={"label": "ONE/billing"})
    second = await ingest_repository_record(db, project_id=project_id, record={"label": "TWO/billing"})
    assert first.id != second.id
    again = await ingest_repository_record(db, project_id=project_id, record={"label": "TWO/billing"})
    assert again.id == second.id


async def test_prose_does_not_turn_a_name_of_another_type_into_the_same_entity(db):
    project_id = await seed_workspace(db)
    repository = await _node(db, project_id, "ledger", "repository", source_refs=["repo:ledger"])

    async def generate(_prompt: str) -> str:
        return '{"entities": [{"name": "Ledger", "type": "service", "description": "Books postings"}]}'

    for source_ref in ("doc:1", "doc:2"):
        await extract_graph_from_text(
            db, project_id=project_id, text="Ledger books postings.", source_ref=source_ref, generate=generate,
            gleaning_rounds=0,
        )
    rows = await db.execute(
        select(KnowledgeGraphNode).where(
            KnowledgeGraphNode.project_id == project_id, KnowledgeGraphNode.node_type == "service"
        )
    )
    [service] = rows.scalars().all()
    assert service.source_refs == ["doc:1", "doc:2"] and repository.source_refs == ["repo:ledger"]


async def test_alias_matching_and_proposals_stay_in_type_and_workspace(db):
    from app.services.knowledge_graph.identity import propose_identity_merges

    project, other = await seed_workspace(db), await seed_workspace(db)
    doc = await _node(db, project, "Shared")
    repo = await upsert_node(db, project_id=project, node_type="repository", node_key="repository-key",
                             display_name="Shared", embed=False)
    await _node(db, other, "Shared")
    assert repo.id != doc.id
    with pytest.raises(IdentityLinkError, match="types"):
        await merge_nodes(db, keep_node_id=doc.id, merge_node_id=repo.id, origin=ORIGIN_AUTOMATIC)
    assert not await propose_identity_merges(db)
    assert not await propose_identity_merges(db, project_id=project)
