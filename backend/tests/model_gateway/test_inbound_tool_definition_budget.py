"""The budget preflight of the inbound gateway routes covers the tool definitions a call sends, once."""

# ruff: noqa: F811  (the shared fixtures are imported, then requested by name)
from __future__ import annotations

import json
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from app.models import BudgetPolicy, Session, User
from app.services.gateway_requests import governed_dispatch
from app.services.model_gateway.inbound import upstream as inbound_upstream

from .conftest import ALIAS, MODEL_GROUP
from .inbound_gateway_support import gateway_setup  # noqa: F401 - fixture
from .model_gateway_openai_responses_support import ROUTE as RESPONSES_ROUTE
from .model_gateway_openai_responses_support import _body as responses_body
from .model_gateway_openai_responses_support import responses_setup  # noqa: F401 - fixture
from .test_inbound_anthropic_gateway import ROUTE as MESSAGES_ROUTE
from .test_inbound_anthropic_gateway import _request_body as messages_body

DESCRIPTION = "d" * 40_000  # about 10,000 estimated tokens; everything else in the bodies stays below 2,000
BELOW_TOOLS = 5_000
ABOVE_ONE_COPY = 16_000  # one copy of the definitions fits, a second one does not
CAPS = ("OCTRYX_AGENT_REQUEST_COST_LIMIT_USD", "OCTRYX_AGENT_SESSION_COST_LIMIT_USD")
UNSIZED_TOOLS = [{"name": "lookup", "input_schema": {"enum": {"a", "b"}}}]


@pytest.fixture(params=["messages", "responses", "responses_namespace"])
async def call(request, client, gateway_setup, responses_setup, monkeypatch):
    for cap in CAPS:
        monkeypatch.setenv(cap, "0")
    if request.param == "messages":
        fake, build = gateway_setup
        monkeypatch.setattr(inbound_upstream, "upstream_transport", lambda: httpx.MockTransport(fake.handle))
        route, body = MESSAGES_ROUTE, messages_body()
        body["tools"][0]["description"] = DESCRIPTION
    else:
        fake, build = responses_setup
        route, body = RESPONSES_ROUTE, responses_body()
        body["tools"][0]["description"] = DESCRIPTION
        if request.param == "responses_namespace":
            body["tools"] = [{"type": "namespace", "name": "server", "tools": body["tools"]}]
    headers = await build()

    async def post() -> Any:
        return await client.post(route, json=body, headers=headers)

    return SimpleNamespace(post=post, body=body, fake=fake, workspace_id=headers["X-Octryx-Workspace"],
                           namespaced=request.param == "responses_namespace")


async def _cap(db, workspace_id: str, **limits: Any) -> None:
    db.add(BudgetPolicy(id=str(uuid.uuid4()), name="cap", project_id=workspace_id, is_active=True,
                        reset_period="daily", **limits))
    await db.commit()


def _forwarded(call) -> dict[str, Any]:
    expected = {**call.body, "model": MODEL_GROUP}
    if call.namespaced:
        [inner] = call.body["tools"][0]["tools"]
        expected["tools"] = [{**inner, "name": f"server__{inner['name']}"}]
    return expected


async def test_tools_over_a_token_cap_are_refused_before_dispatch(call, db):
    await _cap(db, call.workspace_id, daily_token_limit=BELOW_TOOLS)
    response = await call.post()
    assert response.status_code == 403, response.text
    assert response.headers["x-octryx-gateway-reason"] == "budget_exceeded"
    assert call.fake.requests == []


async def test_tools_are_counted_once_and_sent_unchanged(call, db, monkeypatch):
    await _cap(db, call.workspace_id, daily_token_limit=ABOVE_ONE_COPY)
    measured: list[list[dict[str, Any]]] = []
    enforce = governed_dispatch.enforce_budget_limits

    async def recorded(*args: Any, **kwargs: Any) -> Any:
        measured.append(kwargs["messages"])
        return await enforce(*args, **kwargs)

    monkeypatch.setattr(governed_dispatch, "enforce_budget_limits", recorded)
    response = await call.post()
    assert response.status_code == 200, response.text
    [sent] = call.fake.requests
    assert json.loads(sent.content) == _forwarded(call)
    [messages] = measured
    assert str(messages).count(DESCRIPTION) == 1
    assert json.loads(messages[-1]["content"]) == _forwarded(call)["tools"]


async def test_an_uncapped_call_with_large_tools_is_sent_unchanged(call):
    response = await call.post()
    assert response.status_code == 200, response.text
    [sent] = call.fake.requests
    assert json.loads(sent.content) == _forwarded(call)


async def _refusal_of_unsized_tools(db, monkeypatch, **limits: Any) -> Any:
    for cap in CAPS:
        monkeypatch.setenv(cap, "0")
    user = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    session = Session(id=str(uuid.uuid4()), user_id=user.id, status="active")
    db.add(session)
    if limits:
        db.add(BudgetPolicy(id=str(uuid.uuid4()), name="cap", user_id=user.id, is_active=True,
                            reset_period="daily", **limits))
    await db.commit()
    return await governed_dispatch.budget_refusal(
        db, identity=SimpleNamespace(user=user, workspace_id=None), session_id=session.id,
        body={"messages": [{"role": "user", "content": "hello"}], "max_tokens": 10}, tools=UNSIZED_TOOLS,
        admitted=SimpleNamespace(provider_name="gateway", entry=SimpleNamespace(alias=ALIAS)))


@pytest.mark.parametrize("limit", ["daily_token_limit", "daily_cost_limit"])
async def test_tools_of_unknown_size_are_refused_under_a_size_cap(db, monkeypatch, limit):
    refused = await _refusal_of_unsized_tools(db, monkeypatch, **{limit: 1_000_000})
    assert (refused.state, refused.reason, refused.http_status) == ("denied", "budget_request_size_unknown", 403)


async def test_tools_of_unknown_size_pass_without_a_cap(db, monkeypatch):
    assert await _refusal_of_unsized_tools(db, monkeypatch) is None


async def test_a_request_count_limit_still_applies_to_tools_of_unknown_size(db, monkeypatch):
    refused = await _refusal_of_unsized_tools(db, monkeypatch, daily_request_limit=1)
    assert refused.reason == "budget_exceeded"


async def test_unresolved_spend_is_distinct_from_an_unpriced_model(call, monkeypatch):
    from decimal import Decimal

    from app.services.budget.unresolved_cost import UnresolvedCostUnderCostCapError

    async def blocked(*args, **kwargs):
        raise UnresolvedCostUnderCostCapError(
            policy_name="cap", attempts=1, reported_cost=Decimal("0"), limit_value=Decimal("1"))

    monkeypatch.setattr(governed_dispatch, "enforce_budget_limits", blocked)
    response = await call.post()
    assert response.headers["x-octryx-gateway-reason"] == "unresolved_cost_under_cost_cap"
    assert not call.fake.requests
