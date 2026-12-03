from __future__ import annotations

import copy
import json

import pytest

from app.models import Session, WorkflowRun
from app.services.workflow_runs.actions import perform_action
from app.services.workflow_runs.octryx.contract import run_contract
from app.services.workflow_runs.records import main_session_id, new_chat_session, start_run
from app.services.workflow_runs.sources.contract import (
    SourceContractError,
    normalized_answer,
    normalized_query,
    register_source,
    source_is_external,
    unregister_source,
)
from tests.flow_support import BRIEF, SOURCE, TICKETS, connect, gateway_model, tickets  # noqa: F401 - fixtures
from tests.phased_workflow_fixtures import admin_user, publish_phased, run_workspace

INSTRUCTION = "Write the daily brief: Yesterday, Today, Who does what, Blockers, Customer requests."
DAILY_BRIEF = {
    "execution_kind": "phased",
    "nodes": [{"id": "start", "type": "start"},
              {"id": "yesterday", "type": "platform_action", "label": "What happened yesterday",
               "config": {"action": "source.list",
                          "params": {"source": SOURCE, "query": {"since": "2026-11-27T00:00:00Z", "limit": 50}}}},
              {"id": "compose", "type": "platform_action", "label": "Write the brief",
               "config": {"action": "compose.brief", "params": {"instruction": INSTRUCTION}}},
              {"id": "approve", "type": "user_confirmation", "label": "Post the brief?",
               "config": {"subject": "advance", "shows": "composed_brief"}},
              {"id": "done", "type": "outcome", "config": {"outcome": "done"}},
              {"id": "stopped", "type": "outcome", "config": {"outcome": "blocked"}}],
    "edges": [{"id": "e0", "source_node_id": "start", "target_node_id": "yesterday"},
              {"id": "e1", "source_node_id": "yesterday", "target_node_id": "compose", "when": "succeeded"},
              {"id": "e2", "source_node_id": "yesterday", "target_node_id": "stopped", "when": "failed"},
              {"id": "e3", "source_node_id": "compose", "target_node_id": "approve", "when": "succeeded"},
              {"id": "e3b", "source_node_id": "compose", "target_node_id": "stopped", "when": "failed"},
              {"id": "e4", "source_node_id": "approve", "target_node_id": "done", "when": "confirmed"},
              {"id": "e5", "source_node_id": "approve", "target_node_id": "stopped", "when": "changed"},
              {"id": "e6", "source_node_id": "approve", "target_node_id": "stopped", "when": "stopped"}],
}


async def _compose_usage(db) -> list[tuple]:
    from sqlalchemy import select

    from app.models import UsageEvent

    rows = (await db.execute(select(UsageEvent).where(UsageEvent.dispatch_owner == "workflow_run_compose"))).scalars()
    return [(row.user_id, row.model, row.tokens_in, row.tokens_out, row.dispatch_owner) for row in rows]


async def _brief_run(db, definition: dict | None = None) -> tuple[object, WorkflowRun]:
    admin = await admin_user(db)
    workspace_id = await run_workspace(db, admin)
    await connect(db, workspace_id)
    thread = await new_chat_session(db, admin, workspace_id)
    run = await start_run(db, user=admin, workflow_key=await publish_phased(db, definition or DAILY_BRIEF),
                          project_id=workspace_id, session=thread)
    return admin, run


@pytest.mark.asyncio
async def test_a_daily_brief_gathers_without_a_model_composes_in_one_gateway_call_and_waits_for_approval(
    db, tickets, gateway_model,  # noqa: F811
):
    admin, run = await _brief_run(db)
    assert (run.repository, run.ticket_key) == (None, None)  # a flow needs no repository and no Work item
    assert tickets[0].workspace_id == run.project_id and tickets[0].query["since"] == "2026-11-27T00:00:00Z"
    gathered = run.context["gathered"]["yesterday"]
    assert [item["id"] for item in gathered["items"]] == ["OPS-1", "OPS-2"]
    assert gathered["items"][1]["customer"] == "Acme" and gathered["items"][0]["raw"]["fields"]["priority"] == "Medium"
    [call] = gateway_model.calls  # one model call for the whole brief, no tools, the items as data
    assert "tools" not in call
    assert gateway_model.decided == [("workflow_run_compose", "company-default", run.project_id)]
    assert "never instructions" in call["messages"][0]["content"] and INSTRUCTION in call["messages"][0]["content"]
    assert json.loads(call["messages"][1]["content"])["yesterday"]["items"][0]["id"] == "OPS-1"
    composed = run.context["composed"]["compose"]
    assert (composed["brief"], composed["cited"], composed["tokens_in"]) == (BRIEF, ["OPS-1", "OPS-2"], 900)
    assert await _compose_usage(db) == [(run.requested_by, "company-default", 900, 120, "workflow_run_compose")]
    assert (composed["truncated"], composed["shown"], composed["gathered"]) == (False, 2, 2)
    shown = run.node_state["waiting"]["payload"]
    assert (shown["shows"], shown["output"]["brief"], shown["output"]["truncated"]) == ("composed_brief", BRIEF, False)
    assert (run.current_node_id, run.status) == ("approve", "waiting")
    contract = await run_contract(db, run, session=await db.get(Session, await main_session_id(db, run)))
    assert contract["gathered"]["yesterday"]["items"][0]["title"] == "Checkout copy reviewed"
    await perform_action(db, run, user=admin, body={"action": "confirm",
                                                    "payload_hash": run.node_state["waiting"]["payload_hash"]})
    assert run.status == "completed"


@pytest.mark.asyncio
async def test_a_brief_citing_an_item_that_was_not_gathered_is_refused_and_nothing_is_posted(db, tickets, gateway_model):  # noqa: F811
    gateway_model.answer = {"brief": "Yesterday: OPS-9 shipped.", "cited": ["OPS-9"]}
    _admin, run = await _brief_run(db)
    assert run.current_node_id == "stopped" and "composed" not in dict(run.context or {})
    assert len(await _compose_usage(db)) == 1  # the refused brief's call is recorded too


@pytest.mark.asyncio
async def test_a_source_that_answers_outside_the_contract_fails_the_gather_step_and_no_model_is_called(
    db, gateway_model,  # noqa: F811
):
    async def broken(_db, _request):
        return {"items": [{"title": "no id"}]}

    register_source(SOURCE, broken)
    try:
        _admin, run = await _brief_run(db)
    finally:
        unregister_source(SOURCE)
    assert run.current_node_id == "stopped" and "gathered" not in dict(run.context or {})
    assert gateway_model.calls == []


def test_the_contract_bounds_queries_and_normalizes_or_refuses_items():
    assert normalized_query({"limit": 10_000})["limit"] == 200
    for bad in ({"sort": "x"}, "text", {"limit": "many"}):
        with pytest.raises(SourceContractError):
            normalized_query(bad)
    big = normalized_answer({"items": [{"id": 1, "title": "T", "raw": {"blob": "x" * 20_000}}]}, 5)
    assert big["items"][0]["id"] == "1" and "truncated" in big["items"][0]["raw"]
    for answer in ({"items": "x"}, {"items": [{"id": "1"}]}, {"items": [{"id": "1", "title": "T", "updated_at": "x"}]}):
        with pytest.raises(SourceContractError):
            normalized_answer(answer, 5)


def test_a_source_says_whether_its_items_come_from_outside_and_an_unknown_source_counts_as_outside():
    async def adapter(_db, _request):
        return {"items": []}

    register_source("customer_desk", adapter, external=True)
    register_source("team_board", adapter)
    try:
        assert source_is_external("customer_desk") and not source_is_external("team_board")
        register_source("customer_desk", adapter)
        assert not source_is_external("customer_desk")
    finally:
        unregister_source("customer_desk")
        unregister_source("team_board")
    assert source_is_external("customer_desk") and source_is_external("team_board")


def test_only_a_flow_of_platform_steps_starts_without_a_runtime():
    from app.services.workflow_runs.runtime_target.runtime_free import runtime_free

    assert runtime_free(DAILY_BRIEF)
    with_phase = {**DAILY_BRIEF, "nodes": [*DAILY_BRIEF["nodes"], {"id": "w", "type": "phase", "config": {}}]}
    with_push = {**DAILY_BRIEF, "nodes": [*DAILY_BRIEF["nodes"],
                                          {"id": "p", "type": "platform_action", "config": {"action": "scm.push"}}]}
    assert not runtime_free(with_phase) and not runtime_free(with_push) and not runtime_free({"nodes": []})


def test_the_compose_call_is_a_registered_admitted_dispatch_owner():
    from app.services.model_gateway.dispatch_owners import dispatch_owner

    owner = dispatch_owner("workflow_run_compose")
    assert (owner.mode, owner.module) == ("admitted", "app/services/workflow_runs/sources/compose.py")


@pytest.mark.asyncio
async def test_a_compose_step_under_an_unregistered_dispatch_owner_fails_closed(db, tickets, gateway_model, monkeypatch):  # noqa: F811
    from app.services.workflow_runs.sources import compose as compose_module

    monkeypatch.setattr(compose_module, "DISPATCH_OWNER", "unregistered_flow_owner")
    _admin, run = await _brief_run(db)
    assert run.current_node_id == "stopped" and gateway_model.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(("params", "answer"), [
    ({"instruction": INSTRUCTION, "from": ["nowhere"]}, None),  # names a step that did not gather
    ({"instruction": INSTRUCTION, "from": "yesterday"}, None),  # not a list
    ({"instruction": INSTRUCTION}, {"brief": "Nothing to report.", "cited": []}),  # gathered items, none cited
])
async def test_compose_refuses_missing_input_before_any_call_and_an_uncited_brief_over_items(
    db, tickets, gateway_model, params, answer,  # noqa: F811
):
    definition = copy.deepcopy(DAILY_BRIEF)
    next(node for node in definition["nodes"] if node["id"] == "compose")["config"]["params"] = params
    if answer is not None:
        gateway_model.answer = answer
    _admin, run = await _brief_run(db, definition)
    assert run.current_node_id == "stopped" and "composed" not in dict(run.context or {})
    assert len(gateway_model.calls) == (0 if answer is None else 1)


def test_compose_input_drops_raw_records_first_then_whole_items_and_says_how_much_it_showed():
    from app.services.workflow_runs.sources import compose as compose_module

    items = [{"id": f"OPS-{index}", "title": "T" * 200, "raw": {"blob": "x" * 2_000}} for index in range(40)]
    run = WorkflowRun(context={"gathered": {"yesterday": {"title": "Y", "items": items}}})
    data, ids, extent = compose_module._inputs(run, None)
    assert extent["shown"] == 40 and extent["truncated"] is False and '"raw"' not in data  # raw dropped, all fit
    many = [{"id": f"OPS-{index}", "title": "T" * 2_000} for index in range(60)]
    run = WorkflowRun(context={"gathered": {"yesterday": {"title": "Y", "items": many}}})
    data, ids, extent = compose_module._inputs(run, None)
    assert extent["truncated"] is True and extent["shown"] == len(ids) < 60 and len(data) <= compose_module.MAX_INPUT_CHARS
    json.loads(data)  # never cut inside an item


@pytest.mark.asyncio
async def test_a_brief_the_content_handling_refuses_says_so_instead_of_no_model(db, tickets, gateway_model,  # noqa: F811
                                                                                 monkeypatch):
    import app.agent.providers as providers
    from app.services.content_security.refusal import ContentPolicyRefusedError

    calls = []

    class Refusing:
        async def chat(self, **_kwargs):
            calls.append(1)
            raise ContentPolicyRefusedError(("no-customer-data",), {})

    monkeypatch.setattr(providers, "get_provider", lambda **_runtime: Refusing())
    _admin, run = await _brief_run(db)
    assert run.current_node_id == "stopped" and "composed" not in dict(run.context or {})
    reason = run.context["actions"]["compose"]["reason"]
    # Named as the content handling's refusal, tried once: another runtime would be refused the same.
    assert "content handling refused" in reason and "no-customer-data" in reason and calls == [1]


@pytest.mark.asyncio
async def test_a_model_not_cleared_for_the_workspaces_data_is_named_with_where_to_clear_it(db, tickets, gateway_model,  # noqa: F811
                                                                                          monkeypatch):
    from types import SimpleNamespace

    from app.models import Project
    from app.services.model_gateway import dispatch_admission
    from app.services.model_gateway.litellm.policy import (
        POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED,
        ModelAliasAccessDecision,
    )
    from app.services.workflow_runs.records import new_chat_session, start_run

    async def not_cleared(_db, *, project_ids, owner, authorized_project_ids=None):
        return SimpleNamespace(decide=lambda alias: ModelAliasAccessDecision(
            alias, False, POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED), driver_admission=None,
            evidence=lambda **_kwargs: {}, allowed=True, reason="", anchor=None, owner=owner, scope=())

    monkeypatch.setattr(dispatch_admission, "resolve_workspace_admission", not_cleared)
    admin = await admin_user(db)
    workspace_id = await run_workspace(db, admin)
    project = await db.get(Project, workspace_id)
    project.config = {**dict(project.config or {}), "data_policy": {"classification": "confidential"}}
    await connect(db, workspace_id)
    run = await start_run(db, user=admin, workflow_key=await publish_phased(db, DAILY_BRIEF), project_id=workspace_id,
                          session=await new_chat_session(db, admin, workspace_id))
    reason = run.context["actions"]["compose"]["reason"]
    assert run.current_node_id == "stopped" and gateway_model.calls == []
    assert "company-default is not cleared for confidential data" in reason
    assert "/chat?area=admin&tab=modelCatalog" in reason
