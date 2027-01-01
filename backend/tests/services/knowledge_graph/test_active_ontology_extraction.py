"""The ontology version active for a workspace decides what is asked for and what is accepted."""

import json

import pytest
from sqlalchemy import select

from app.models import KnowledgeGraphNode, KnowledgeOntologyVersion
from app.services.knowledge_graph import extract_graph_from_text
from tests.knowledge_evidence_seed_support import seed_workspace

ANSWER = json.dumps({
    "entities": [
        {"name": "Left Bracket", "type": "widget"},
        {"name": "Right Bracket", "type": "Widget"},
        {"name": "Ledger Backend", "type": "service"},
    ],
    "relations": [
        {"source": "Left Bracket", "target": "Right Bracket", "type": "fits"},
        {"source": "Left Bracket", "target": "Right Bracket", "type": "depends_on"},
        {"source": "Left Bracket", "target": "Never Extracted", "type": "fits"},
    ],
})


async def _activate(db, project_id, *, status="active", version=1):
    db.add(KnowledgeOntologyVersion(
        project_id=project_id, project_scope=project_id, version=version, status=status,
        entity_types=["widget"], relation_types=["fits"],
    ))
    await db.flush()


async def _extract(db, project_id, *, rounds=0):
    prompts = []

    async def generate(prompt):
        prompts.append(prompt)
        return ANSWER

    result = await extract_graph_from_text(
        db, project_id=project_id, text="Brackets fit together.", source_ref="doc:1", generate=generate,
        gleaning_rounds=rounds,
    )
    rows = await db.execute(select(KnowledgeGraphNode.node_type).where(KnowledgeGraphNode.project_id == project_id))
    return result, prompts, set(rows.scalars())


async def test_the_active_version_drives_every_prompt_and_the_accepted_types(db):
    project_id = await seed_workspace(db)
    await _activate(db, project_id)
    result, prompts, types = await _extract(db, project_id, rounds=1)
    assert len(prompts) == 2
    assert all("widget" in prompt and "fits" in prompt and "deploys_to" not in prompt for prompt in prompts)
    assert types == {"widget"}
    assert (result["entities"], result["relations"]) == (2, 1)


async def test_rejected_types_are_reported_and_a_missing_endpoint_is_not_one(db):
    project_id = await seed_workspace(db)
    await _activate(db, project_id)
    result, _, _ = await _extract(db, project_id)
    assert result["outside_ontology"] == {"entities": 1, "relations": 1}


@pytest.mark.parametrize("scenario", ["draft", "other_workspace"])
async def test_a_draft_or_another_workspaces_version_changes_nothing(db, scenario):
    project_id = await seed_workspace(db)
    if scenario == "draft":
        await _activate(db, project_id, status="draft")
    else:
        await _activate(db, await seed_workspace(db))
    result, prompts, types = await _extract(db, project_id)
    assert "widget" not in prompts[0] and "deploys_to" in prompts[0]
    assert types == {"service"}
    assert result["outside_ontology"] == {"entities": 2, "relations": 2}
