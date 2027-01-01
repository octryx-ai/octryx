"""A workflow run's Codex model is a ceiling on the governed Responses route: the call runs on it, or not at all."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from app.models import LLMProvider, Session, UsageEvent, WorkflowRunSession
from app.services.model_gateway.inbound import upstream as inbound_upstream
from app.services.workflow_runs.octryx.model_guard import EVENT_MODEL_MAPPED
from app.services.workflow_runs.records import new_chat_session, start_run
from tests.model_gateway.inbound_model_picker_support import _alias, _workspace
from tests.model_gateway.model_gateway_openai_responses_support import ROUTE, FakeResponsesGateway, _body
from tests.phased_workflow_fixtures import admin_user, phased_definition, publish_phased
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture

pytestmark = pytest.mark.usefixtures("scripted_pool")

SMALL, LARGE = "gpt-6-luna", "gpt-6-astra"
CATALOG = {SMALL: _alias("small-group"), LARGE: _alias("large-group")}


@pytest.fixture
def upstream(monkeypatch) -> FakeResponsesGateway:
    fake = FakeResponsesGateway()
    monkeypatch.setattr(inbound_upstream, "upstream_transport", lambda: httpx.MockTransport(fake.handle))
    return fake


def _asking(model: str, **extra: Any) -> dict[str, Any]:
    return {**_body(stream=False), "model": model, **extra}


async def _in_a_small_run(client, db, upstream, **workspace: Any):
    workspace_id, headers = await _workspace(db, policy=None, **workspace)
    upstream.model = "small-group"
    first = await client.post(ROUTE, json=_asking(SMALL), headers=headers)
    assert first.status_code == 200, first.text
    session = (await db.execute(select(Session).where(Session.origin == "model_gateway"))).scalar_one()
    admin = await admin_user(db)
    run = await start_run(db, user=admin, workflow_key=await publish_phased(db, phased_definition()),
                          project_id=workspace_id, session=await new_chat_session(db, admin, workspace_id))
    run.context = {**dict(run.context or {}), "runtime_target": {"kind": "device", "model": SMALL}}
    db.add(WorkflowRunSession(run_id=run.id, session_id=session.id, role="child", runtime="octryx_claude"))
    await db.commit()
    upstream.requests.clear()
    return run, headers


async def test_a_model_above_the_runs_model_is_dispatched_and_billed_as_the_runs_model(client, db, upstream):
    run, headers = await _in_a_small_run(client, db, upstream, grant=(SMALL, LARGE), catalog=CATALOG)

    response = await client.post(ROUTE, json=_asking(LARGE), headers=headers)

    assert [json.loads(sent.content)["model"] for sent in upstream.requests] == ["small-group"]
    assert response.status_code == 200, response.text
    assert response.json()["model"] == SMALL
    assert set((await db.execute(select(UsageEvent.model))).scalars()) == {SMALL}
    await db.refresh(run)
    assert run.context[EVENT_MODEL_MAPPED] == [LARGE]


async def test_a_runs_model_the_call_cannot_use_refuses_it_and_never_keeps_the_larger_one(client, db, upstream):
    catalog = {**CATALOG, SMALL: {**CATALOG[SMALL], "capabilities": {"tools": False}}}
    _run, headers = await _in_a_small_run(client, db, upstream, grant=(SMALL, LARGE), catalog=CATALOG)
    provider = (await db.execute(select(LLMProvider).where(LLMProvider.name == "litellm-a"))).scalar_one()
    section = provider.config_json["litellm_gateway"]
    provider.config_json = {"litellm_gateway": {**section, "aliases": catalog}}
    await db.commit()

    response = await client.post(ROUTE, json=_asking(LARGE), headers=headers)

    assert upstream.requests == []
    assert response.headers["x-octryx-gateway-reason"] == "capability_not_declared_for_alias"
