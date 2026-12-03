from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import FlowDefinition, FlowDefinitionVersion
from app.services.flows.blocks import block_specs, compile_blocks
from app.services.flows.generation import line_problem, offered
from app.services.workflow_runs.sources.contract import SourceContractError, SourceRequest, list_items
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person

REFUSAL = "'The change that started this flow' takes no time window or filter, not since"
WINDOWED = [{"kind": "gather", "source": "trigger", "query": {"since": "-24h"}},
            {"kind": "compose", "instruction": "Only the request that changed."}]
CLEAN = [{"kind": "gather", "source": "trigger", "query": {}}, WINDOWED[1]]


async def _triggered_flow(client, db) -> tuple[dict, str]:
    _author, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    assert (await client.put(f"{FLOWS}/{flow['id']}/when", json={"when": [{"type": "work_item.created"}]},
                             headers=headers)).status_code == 200
    return headers, flow["id"]


@pytest.mark.asyncio
async def test_a_window_on_the_trigger_source_is_refused_at_save_and_the_clean_line_saves(client, db, tickets):  # noqa: F811
    headers, flow_id = await _triggered_flow(client, db)

    refused = await client.put(f"{FLOWS}/{flow_id}/draft", json={"blocks": WINDOWED}, headers=headers)

    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "flow_blocks_invalid"
    assert REFUSAL in refused.json()["detail"]["message"]
    assert (await client.put(f"{FLOWS}/{flow_id}/draft", json={"blocks": CLEAN}, headers=headers)).status_code == 200


@pytest.mark.asyncio
async def test_a_flow_saved_with_a_window_before_still_opens_but_never_publishes(client, db, tickets):  # noqa: F811
    headers, flow_id = await _triggered_flow(client, db)
    assert (await client.put(f"{FLOWS}/{flow_id}/draft", json={"blocks": CLEAN}, headers=headers)).status_code == 200
    draft = (await db.execute(select(FlowDefinitionVersion).join(FlowDefinition).where(
        FlowDefinitionVersion.status == "draft").order_by(FlowDefinitionVersion.created_at.desc()))).scalars().first()
    draft.definition_json = compile_blocks(WINDOWED, checked=False)  # as an editor before this fix saved it
    await db.commit()

    opened = (await client.get(f"{FLOWS}/{flow_id}/editor", headers=headers)).json()
    published = await client.post(f"{FLOWS}/{flow_id}/publish", headers=headers)

    assert opened["draft"][0]["query"] == {"since": "-24h"}  # it opens, so the editor can drop the window
    assert published.status_code == 422 and REFUSAL in published.json()["detail"]["message"]


@pytest.mark.asyncio
async def test_a_run_of_such_a_flow_names_the_fix_and_the_sources_list_says_what_each_takes(client, db, tickets):  # noqa: F811
    _member, headers, workspace_id = await _person(client, db, "member")
    with pytest.raises(SourceContractError) as refused:
        await list_items(db, "trigger", SourceRequest(workspace_id, {"since": "-24h"}, None, {}))
    assert refused.value.code == "source_query_invalid"
    assert "remove it from the Read block and save the flow again" in str(refused.value)
    listed = (await client.get(f"{FLOWS}/sources", params={"workspace_id": workspace_id}, headers=headers)).json()
    fields = {source["key"]: source["query_fields"] for source in listed["sources"]}
    assert fields["trigger"] == ["limit"] and fields["synthetic_tickets"] is None


def test_flow_generation_feeds_the_refusal_back_for_a_window_on_the_trigger_source():
    kinds = {spec.kind for spec in block_specs() if offered(spec)}

    problem = line_problem(WINDOWED, {"trigger"}, kinds)

    assert problem is not None and REFUSAL in problem
    assert line_problem(CLEAN, {"trigger"}, kinds) is None
