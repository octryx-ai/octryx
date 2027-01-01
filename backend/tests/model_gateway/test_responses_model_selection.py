"""Which model a Responses call runs on: the named alias, exactly, or an explicit refusal before any dispatch."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from app.models import Project
from app.services.model_gateway.inbound import upstream as inbound_upstream
from tests.model_gateway.inbound_model_picker_support import (
    CATALOG,
    NO_TOOLS,
    SECOND,
    UNGRANTED,
    _alias,
    _ids,
    _workspace,
)
from tests.model_gateway.model_gateway_openai_responses_support import ROUTE, FakeResponsesGateway, _body
from tests.policy_engine_support import use_custom_policies

from .conftest import ALIAS, MODEL_GROUP

MODELS_ROUTE = "/api/v1/model-gateway/openai/v1/models"
GROUPS = {ALIAS: MODEL_GROUP, SECOND: "second-group", NO_TOOLS: "plain-group"}


@pytest.fixture
def upstream(monkeypatch) -> FakeResponsesGateway:
    fake = FakeResponsesGateway()
    monkeypatch.setattr(inbound_upstream, "upstream_transport", lambda: httpx.MockTransport(fake.handle))
    return fake


def _asking(model: Any, **extra: Any) -> dict[str, Any]:
    return {**_body(stream=False), "model": model, **extra}


def _refused(response: httpx.Response, fake: FakeResponsesGateway) -> tuple[int, str]:
    assert fake.requests == [], "a refused model is never dispatched"
    reason = response.headers["x-octryx-gateway-reason"]
    assert response.json()["error"]["code"] == reason
    return response.status_code, reason


async def _allow_engines(db, workspace_id: str, *engines: str) -> None:
    project = await db.get(Project, workspace_id)
    project.config = {**project.config, "agent_gateway_policy": {"engines": {"allowed": list(engines)}}}
    await db.commit()


@pytest.mark.parametrize("alias", [ALIAS, SECOND])
async def test_the_named_alias_selects_its_own_model_group(client, db, upstream, alias):
    _workspace_id, headers = await _workspace(db, policy=None)
    upstream.model = GROUPS[alias]

    response = await client.post(ROUTE, json=_asking(f" {alias} "), headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["model"] == alias
    assert [json.loads(sent.content)["model"] for sent in upstream.requests] == [GROUPS[alias]]


async def test_every_listed_model_is_callable_with_tools_and_no_other_is(client, db, upstream):
    _workspace_id, headers = await _workspace(db, policy=None)
    listed = _ids((await client.get(MODELS_ROUTE, headers=headers)).json())

    callable_aliases = []
    for alias in CATALOG:
        upstream.model = GROUPS.get(alias, "other-group")
        if (await client.post(ROUTE, json=_asking(alias), headers=headers)).status_code == 200:
            callable_aliases.append(alias)

    assert listed == callable_aliases == [ALIAS, SECOND]


@pytest.mark.parametrize("model", ["octryx-unknown", ALIAS.upper(), f"company/{ALIAS}", MODEL_GROUP])
async def test_an_unrecognised_name_is_denied_never_mapped_to_a_near_match(client, db, upstream, model):
    _workspace_id, headers = await _workspace(db, policy=None)

    response = await client.post(ROUTE, json=_asking(model), headers=headers)

    assert _refused(response, upstream) == (403, "alias_not_listed")


@pytest.mark.parametrize("model", [None, "", "  ", 7, [ALIAS]])
async def test_a_call_without_a_model_gets_no_default(client, db, upstream, model):
    _workspace_id, headers = await _workspace(db, policy=None)

    response = await client.post(ROUTE, json=_asking(model), headers=headers)

    assert _refused(response, upstream) == (400, "request_body_invalid")


async def test_an_ungranted_alias_is_denied(client, db, upstream):
    _workspace_id, headers = await _workspace(db, policy=None)

    response = await client.post(ROUTE, json=_asking(UNGRANTED), headers=headers)

    assert _refused(response, upstream)[0] == 403


async def test_an_alias_two_providers_list_is_refused_as_ambiguous(client, db, upstream):
    _workspace_id, headers = await _workspace(db, policy=None, second_provider={SECOND: _alias("second-group")})

    response = await client.post(ROUTE, json=_asking(SECOND), headers=headers)

    assert _refused(response, upstream)[1] == "alias_provider_ambiguous"


async def test_an_alias_the_policy_forbids_is_neither_listed_nor_callable(client, db, upstream):
    _workspace_id, headers = await _workspace(db, policy=None)
    use_custom_policies(f'@id("no-second")\nforbid (principal, action == Action::"call_model", '
                        f'resource == ModelAlias::"{SECOND}");', mode="enforce")

    assert _ids((await client.get(MODELS_ROUTE, headers=headers)).json()) == [ALIAS]
    response = await client.post(ROUTE, json=_asking(SECOND), headers=headers)
    assert _refused(response, upstream)[0] == 403


async def test_an_alias_without_the_tools_capability_answers_only_calls_without_tools(client, db, upstream):
    _workspace_id, headers = await _workspace(db, policy=None)
    upstream.model = GROUPS[NO_TOOLS]

    with_tools = await client.post(ROUTE, json=_asking(NO_TOOLS), headers=headers)
    assert _refused(with_tools, upstream)[1] == "capability_not_declared_for_alias"

    plain = await client.post(ROUTE, json=_asking(NO_TOOLS, tools=[], input="Say hello."), headers=headers)
    assert plain.status_code == 200, plain.text
    assert json.loads(upstream.requests[-1].content)["model"] == GROUPS[NO_TOOLS]


async def test_a_workspace_without_codex_lists_no_models_on_the_codex_route(client, db, upstream):
    workspace_id, headers = await _workspace(db, policy=None)
    await _allow_engines(db, workspace_id, "claude_code")

    called = await client.post(ROUTE, json=_asking(ALIAS), headers=headers)
    listed = await client.get(MODELS_ROUTE, headers=headers)

    assert _refused(called, upstream) == _refused(listed, upstream) == (403, "engine_not_allowed_in_workspace")
    claude = await client.get("/api/v1/model-gateway/anthropic/v1/models", headers=headers)
    assert _ids(claude.json()) == [ALIAS, SECOND], "the Claude Code list does not depend on Codex"


async def test_an_explicit_null_answer_budget_is_the_alias_default(client, db, upstream):
    catalog = {ALIAS: _alias(MODEL_GROUP, max_output_tokens=4096)}
    _workspace_id, headers = await _workspace(db, policy=None, catalog=catalog)

    response = await client.post(ROUTE, json=_asking(ALIAS, max_output_tokens=None), headers=headers)

    assert response.status_code == 200, response.text
    assert json.loads(upstream.requests[-1].content)["max_output_tokens"] == 4096


@pytest.mark.parametrize("limit", ["²", "٣", "9" * 5000])
async def test_a_list_limit_that_is_no_plain_number_is_refused_not_an_error(client, db, limit):
    _workspace_id, headers = await _workspace(db, policy=None)

    response = await client.get("/api/v1/model-gateway/anthropic/v1/models", params={"limit": limit}, headers=headers)

    assert response.status_code == 400
    assert "model_list_query_invalid" in response.json()["error"]["message"]
