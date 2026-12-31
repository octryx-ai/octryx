"""Decisions of one gateway layer that a later layer must keep: the run's Codex ceiling up to the upstream request,
the event framing up to the alias and usage, and a billed answer up to its usage row."""

from __future__ import annotations

import copy
import json
import uuid
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from app.models import LLMProvider, Session, UsageEvent
from app.services.gateway_contract.agent import EXTERNAL_AGENT_TYPE, SESSION_KEY_METADATA
from app.services.gateway_contract.alias_catalog import resolve_alias_admission
from app.services.governed_agent_run.context import ExecutionContext
from app.services.governed_agent_run.model_call import GovernedModelCall
from app.services.governed_agent_run.refusals import RunRefusal
from app.services.model_gateway.inbound.anthropic_stream import Observation
from app.services.model_gateway.inbound.responses_stream import ResponsesSseRelay
from app.services.workflow_runs.records import bind_session, new_chat_session, start_run
from tests.phased_workflow_fixtures import admin_user, phased_definition, publish_phased
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture

from .conftest import (
    ALIAS,
    CATALOG_TURN_COST,
    MESSAGES,
    MODEL_GROUP,
    FakeLiteLLMGateway,
    chat_body,
    gateway_config,
    gateway_runtime,
    gateway_section,
    granted_project_config,
)
from .inbound_gateway_support import gateway_setup  # noqa: F401 - fixture
from .model_gateway_openai_responses_support import (  # noqa: F401
    ROUTE,
    USAGE,
    _body,
    _response,
    _sse,
    responses_setup,
)

CLAUDE, CLAUDE_ABOVE = "claude-haiku-5-5", "claude-opus-5-5"
CODEX_LOW, CODEX_CEILING, CODEX_ABOVE = "gpt-6-luna", "gpt-6.1-sol", "gpt-6-astra"
RUN_ALIASES = (CLAUDE, CLAUDE_ABOVE, CODEX_LOW, CODEX_CEILING, CODEX_ABOVE)
OWNER = "work_item_analysis"
# ``str.splitlines`` ends a line at each of these; JSON allows them raw in a string and SSE does not end a line there.
RAW_SEPARATORS = [pytest.param("\u2028", id="U+2028"), pytest.param("\u2029", id="U+2029"),
                  pytest.param("\u0085", id="U+0085")]


def _group(alias: str) -> str:
    return f"group-{alias}"


# --- 1. The run's Codex ceiling reaches the upstream request ---------------------------------------------------------


async def _codex_session_in_a_run(db, headers: dict[str, str], *, phase_model: str) -> None:
    provider = (await db.execute(select(LLMProvider).where(LLMProvider.is_active.is_(True)))).scalar_one()
    section = gateway_section()
    section["aliases"] = {alias: {**section["aliases"][ALIAS], "model_group": _group(alias)} for alias in RUN_ALIASES}
    provider.config_json = {"litellm_gateway": section}

    admin, workspace_id = await admin_user(db), headers["X-Octryx-Workspace"]
    definition = phased_definition()
    if phase_model:
        next(node for node in definition["nodes"] if node["id"] == "work")["config"]["model"] = phase_model
    run = await start_run(db, user=admin, workflow_key=await publish_phased(db, definition), project_id=workspace_id,
                          session=await new_chat_session(db, admin, workspace_id))
    run.context = {**dict(run.context or {}), "runtime_target": {"kind": "device", "model": CODEX_CEILING}}
    session = Session(id=str(uuid.uuid4()), user_id=admin.id, project_id=workspace_id, status="active",
                      agent_type=EXTERNAL_AGENT_TYPE, origin="model_gateway",
                      metadata_={SESSION_KEY_METADATA: headers["X-Octryx-Session"]})
    db.add(session)
    await db.flush()
    await bind_session(db, run, session)
    await db.commit()


@pytest.mark.usefixtures("scripted_pool")
@pytest.mark.parametrize("phase_model", [pytest.param("", id="codex-only"), pytest.param(CLAUDE, id="mixed")])
@pytest.mark.parametrize(("requested", "expected"), [
    pytest.param(CODEX_ABOVE, CODEX_CEILING, id="above"),
    pytest.param(CODEX_CEILING, CODEX_CEILING, id="at"),
    pytest.param(CODEX_LOW, CODEX_LOW, id="below"),
    pytest.param(CLAUDE, CLAUDE, id="explicit-cross-provider-alias"),
])
async def test_the_upstream_gets_the_codex_model_the_run_allows(
    client, db, responses_setup, phase_model, requested, expected,  # noqa: F811
):
    await _assert_served(client, db, responses_setup, phase_model=phase_model, requested=requested, expected=expected)


@pytest.mark.usefixtures("scripted_pool")
@pytest.mark.parametrize(("phase_model", "expected"), [
    pytest.param(CLAUDE, CLAUDE, id="mixed"),
    pytest.param("", CLAUDE_ABOVE, id="codex-only"),
])
async def test_a_granted_claude_model_respects_the_runs_claude_ceiling_on_the_responses_route(
    client, db, responses_setup, phase_model, expected,  # noqa: F811
):
    await _assert_served(client, db, responses_setup, phase_model=phase_model, requested=CLAUDE_ABOVE,
                         expected=expected)


async def _assert_served(client, db, setup, *, phase_model: str, requested: str, expected: str) -> None:
    fake, build = setup

    def handle(request: httpx.Request) -> httpx.Response:
        fake.requests.append(request)
        served = json.loads(request.content)["model"]
        return httpx.Response(200, json=_response(served, "completed", usage=USAGE))

    fake.handle = handle
    headers = await build(allowed_aliases=RUN_ALIASES)
    await _codex_session_in_a_run(db, headers, phase_model=phase_model)

    response = await client.post(ROUTE, json={**_body(stream=False), "model": requested}, headers=headers)

    assert response.status_code == 200, response.text
    assert [json.loads(sent.content)["model"] for sent in fake.requests] == [_group(expected)]
    assert response.json()["model"] == expected
    assert (await db.execute(select(UsageEvent.model))).scalars().all() == [expected]


# --- 2. A raw Unicode separator inside a JSON string is data, not the end of an SSE line -----------------------------


def _raw_sse(payload: dict[str, Any]) -> bytes:
    return f"event: {payload['type']}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()


def _separator_stream(text: str) -> bytes:
    output = [{"type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
               "content": [{"type": "output_text", "text": text, "annotations": []}]}]
    return b"".join([
        _raw_sse({"type": "response.created", "response": _response(MODEL_GROUP)}),
        _raw_sse({"type": "response.completed",
                  "response": _response(MODEL_GROUP, "completed", usage=USAGE, output=output)}),
    ])


# Only LF ends a line here, as in an SSE client: ``splitlines`` would hide the defect in the test itself.
def _events(stream: bytes) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in stream.decode("utf-8").split("\n") if line.startswith("data: ")]


@pytest.mark.parametrize("separator", RAW_SEPARATORS)
def test_a_raw_separator_keeps_the_alias_in_the_completed_event(separator):
    text = f"first{separator}second"
    entry = resolve_alias_admission(ALIAS, gateway_config()).entry
    relay = ResponsesSseRelay(entry=entry, observation=Observation())

    relayed = b"".join([*relay.feed(_separator_stream(text)), *relay.finish()])

    completed = _events(relayed)[-1]
    assert completed["type"] == "response.completed"
    assert completed["response"]["output"][0]["content"][0]["text"] == text
    assert completed["response"]["model"] == ALIAS
    assert MODEL_GROUP.encode() not in relayed


@pytest.mark.parametrize("separator", [pytest.param(" ", id="control"), *RAW_SEPARATORS])
async def test_a_raw_separator_keeps_the_usage_of_the_completed_event(
    client, db, responses_setup, separator,  # noqa: F811
):
    fake, build = responses_setup
    stream = _separator_stream(f"first{separator}second")
    fake.handle = lambda _request: httpx.Response(200, content=stream, headers={"content-type": "text/event-stream"})

    response = await client.post(ROUTE, json=_body(), headers=await build())

    assert response.status_code == 200, response.text
    [usage] = (await db.execute(select(UsageEvent))).scalars().all()
    assert (usage.tokens_in, usage.cache_read_tokens, usage.tokens_out) == (1000, 200, 500)


# --- 3. An answer the upstream billed is accounted, also when it is empty --------------------------------------------


@pytest.mark.parametrize("content", [pytest.param("gateway answer", id="control"), pytest.param("", id="empty")])
async def test_a_billed_governed_answer_is_accounted_once(db, build_gateway_client, content):
    from app.models import Project

    admin = await admin_user(db)
    project = Project(id=str(uuid.uuid4()), name=f"ws-{uuid.uuid4().hex[:8]}", config=granted_project_config(),
                      is_active=True)
    db.add(project)
    await db.flush()
    session = await new_chat_session(db, admin, project.id)
    payload = copy.deepcopy(chat_body())
    payload["choices"][0]["message"]["content"] = content
    upstream = FakeLiteLLMGateway(chat_payload=payload)
    call = GovernedModelCall(
        db, ExecutionContext(run_id="run-1", attempt_id="attempt-1", session_id=session.id, workspace_id=project.id,
                             user_id=admin.id),
        [gateway_runtime()], get_provider=lambda **_: build_gateway_client(upstream), dispatch_owner=OWNER)

    if content:
        assert (await call(MESSAGES, None))["content"] == content
    else:
        with pytest.raises(RunRefusal) as refused:
            await call(MESSAGES, None)
        assert refused.value.error_code == "provider_error"

    assert len(upstream.chat_requests) == 1
    rows = (await db.execute(select(UsageEvent).where(UsageEvent.session_id == session.id))).scalars().all()
    assert [(row.model, row.tokens_in, row.tokens_out, Decimal(str(row.cost)), row.dispatch_owner) for row in rows] \
        == [(ALIAS, 1000, 500, CATALOG_TURN_COST, OWNER)]
