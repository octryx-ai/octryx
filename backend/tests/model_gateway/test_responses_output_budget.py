"""The budget preflight of a Responses call counts the output limit that is sent upstream, not the one asked for."""

# ruff: noqa: F811  (the shared fixtures are imported, then requested by name)
from __future__ import annotations

import json
import uuid
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from app.models import BudgetPolicy
from app.services.gateway_requests import governed_dispatch, openai_service
from app.services.gateway_requests import service as service_module

from .inbound_gateway_support import gateway_setup  # noqa: F401 - fixture
from .model_gateway_openai_responses_support import ROUTE, _body, responses_setup  # noqa: F401 - fixture

FLOOR = openai_service.LOCAL_MIN_OUTPUT_TOKENS
ALIAS_DEFAULT = 20_000
BELOW_FLOOR = 5_000  # the test body itself is estimated far below this
OMITTED = object()


@pytest.fixture
async def gateway(client, responses_setup, monkeypatch):
    for cap in ("OCTRYX_AGENT_REQUEST_COST_LIMIT_USD", "OCTRYX_AGENT_SESSION_COST_LIMIT_USD"):
        monkeypatch.setenv(cap, "0")
    fake, build = responses_setup
    headers = await build()
    counted: list[int] = []
    enforce = governed_dispatch.enforce_budget_limits
    admit = service_module.admit_inbound_call

    async def recorded(*args: Any, **kwargs: Any) -> Any:
        counted.append(kwargs["max_completion_tokens"])
        return await enforce(*args, **kwargs)

    monkeypatch.setattr(governed_dispatch, "enforce_budget_limits", recorded)

    def configure(*, default: int | None, local: bool) -> None:
        async def admitted(*args: Any, **kwargs: Any) -> Any:
            found = await admit(*args, **kwargs)
            return replace(found, entry=replace(found.entry, max_output_tokens=default))

        monkeypatch.setattr(service_module, "admit_inbound_call", admitted)
        monkeypatch.setattr(openai_service, "local_upstream", lambda _base_url: local)

    async def post(asked: Any = OMITTED) -> Any:
        body = _body() if asked is OMITTED else {**_body(), "max_output_tokens": asked}
        return await client.post(ROUTE, json=body, headers=headers)

    return SimpleNamespace(configure=configure, post=post, counted=counted, fake=fake,
                           workspace_id=headers["X-Octryx-Workspace"])


async def _token_cap(db, workspace_id: str, limit: int) -> None:
    db.add(BudgetPolicy(id=str(uuid.uuid4()), name="cap", project_id=workspace_id, is_active=True,
                        reset_period="daily", daily_token_limit=limit))
    await db.commit()


@pytest.mark.parametrize(("asked", "default", "local", "effective"), [
    (OMITTED, ALIAS_DEFAULT, False, ALIAS_DEFAULT),
    (None, ALIAS_DEFAULT, False, ALIAS_DEFAULT),
    (100, ALIAS_DEFAULT, False, 100),
    (30_000, ALIAS_DEFAULT, False, 30_000),
    (OMITTED, None, True, FLOOR),
    (None, None, True, FLOOR),
    (100, ALIAS_DEFAULT, True, FLOOR),
    (OMITTED, 4_096, True, FLOOR),
    (OMITTED, ALIAS_DEFAULT, True, ALIAS_DEFAULT),
    (30_000, None, True, 30_000),
])
async def test_the_preflight_counts_the_limit_sent_upstream(gateway, asked, default, local, effective):
    gateway.configure(default=default, local=local)
    response = await gateway.post(asked)
    assert response.status_code == 200, response.text
    [sent] = gateway.fake.requests
    assert json.loads(sent.content)["max_output_tokens"] == effective
    assert gateway.counted == [effective]


async def test_without_any_limit_none_is_invented(gateway):
    gateway.configure(default=None, local=False)
    response = await gateway.post()
    assert response.status_code == 200, response.text
    [sent] = gateway.fake.requests
    assert "max_output_tokens" not in json.loads(sent.content)
    assert gateway.counted == [0]


@pytest.mark.parametrize(("asked", "default", "local"), [
    (OMITTED, ALIAS_DEFAULT, False), (None, ALIAS_DEFAULT, False), (100, None, True),
])
async def test_an_applied_limit_over_the_token_cap_is_refused_before_dispatch(gateway, db, asked, default, local):
    gateway.configure(default=default, local=local)
    await _token_cap(db, gateway.workspace_id, BELOW_FLOOR)
    response = await gateway.post(asked)
    assert response.status_code == 403, response.text
    assert response.headers["x-octryx-gateway-reason"] == "budget_exceeded"
    assert gateway.fake.requests == []


async def test_a_small_explicit_limit_still_fits_the_token_cap(gateway, db):
    gateway.configure(default=ALIAS_DEFAULT, local=False)
    await _token_cap(db, gateway.workspace_id, BELOW_FLOOR)
    response = await gateway.post(100)
    assert response.status_code == 200, response.text


async def test_a_rerouted_call_counts_the_limit_of_the_alias_it_runs_on(gateway, monkeypatch):
    gateway.configure(default=4_096, local=False)
    plan = openai_service.governed_plan

    async def rerouted(*args: Any, admitted: Any, **kwargs: Any) -> Any:
        target = replace(admitted, entry=replace(admitted.entry, max_output_tokens=ALIAS_DEFAULT))
        return await plan(*args, admitted=target, **kwargs)

    monkeypatch.setattr(openai_service, "governed_plan", rerouted)
    response = await gateway.post()
    assert response.status_code == 200, response.text
    assert json.loads(gateway.fake.requests[-1].content)["max_output_tokens"] == ALIAS_DEFAULT
    assert gateway.counted == [ALIAS_DEFAULT]
