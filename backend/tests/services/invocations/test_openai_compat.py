from __future__ import annotations

import uuid

import openai
import pytest

from app.api.routes.integrations import openai_compat
from app.models import AgentDefinition, DeviceJob, Message, Session
from app.services.devices.run_trace import device_answer_key
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.services.invocations.invocation_support import integration_key, scripted_starts

pytestmark = pytest.mark.asyncio
ANSWER = "SHOP-101 ships on Friday."


async def _agent(db, owner_id: str, workspace_id: str) -> str:
    agent = AgentDefinition(id=str(uuid.uuid4()), owner_id=owner_id, project_id=workspace_id, name="Order desk",
                            description="", goal="", system_prompt="", output_prompt="", is_active=True)
    db.add(agent)
    await db.commit()
    return agent.id


async def _answered_turn(db, principal_id: str, workspace_id: str) -> DeviceJob:
    session = Session(id=str(uuid.uuid4()), user_id=principal_id, project_id=workspace_id, origin="chat")
    db.add(session)
    await db.flush()
    job = DeviceJob(owner_user_id=principal_id, session_id=session.id, workspace_id=workspace_id, folder="/w",
                    profile="governed", status="idle", turn_id=uuid.uuid4().hex, turn_count=1)
    db.add(job)
    await db.flush()
    db.add(Message(session_id=session.id, role="assistant", content=ANSWER, idempotency_key=device_answer_key(job)))
    await db.commit()
    return job


def _client(client, raw_key: str) -> openai.AsyncOpenAI:
    return openai.AsyncOpenAI(api_key=raw_key, base_url=str(client.base_url).rstrip("/") + "/api/v1/openai/v1",
                              http_client=client, max_retries=0)


async def _setup(client, auth_headers, db, monkeypatch, scopes=("sessions:write",)):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, key = await integration_key(client, auth_headers, workspace_id, list(scopes))
    job = await _answered_turn(db, integration["principal_user_id"], workspace_id)
    calls = scripted_starts(monkeypatch, {"session_id": job.session_id, "device_job_id": job.id})
    return workspace_id, integration, key["X-API-Key"], calls


async def test_the_openai_client_runs_a_completion_against_an_agent(client, auth_headers, db, monkeypatch):
    _workspace, _integration, raw, calls = await _setup(client, auth_headers, db, monkeypatch)
    answer = await _client(client, raw).chat.completions.create(
        model="octryx-agent/agent-0001", messages=[{"role": "system", "content": "Be brief."},
                                                   {"role": "user", "content": "When does SHOP-101 ship?"}])
    assert answer.choices[0].message.content == ANSWER
    [(kind, key, value)] = calls
    assert (kind, key) == ("agent", "agent-0001")
    assert "system: Be brief." in value["prompt"] and value["prompt"].endswith("When does SHOP-101 ship?")


async def test_the_openai_client_streams_a_completion(client, auth_headers, db, monkeypatch):
    _workspace, _integration, raw, _calls = await _setup(client, auth_headers, db, monkeypatch)
    stream = await _client(client, raw).chat.completions.create(
        model="octryx-agent/agent-0001", messages=[{"role": "user", "content": "When?"}], stream=True)
    text = "".join([part.choices[0].delta.content or "" async for part in stream])
    assert text == ANSWER


async def test_the_models_are_the_workspace_agents_and_never_a_raw_alias(client, auth_headers, db, monkeypatch):
    workspace_id, integration, raw, calls = await _setup(client, auth_headers, db, monkeypatch)
    other = await seed_workspace(db)
    agent_id = await _agent(db, integration["created_by_user_id"], workspace_id)
    foreign = await _agent(db, integration["created_by_user_id"], other)
    listed = [model.id async for model in _client(client, raw).models.list()]
    assert f"octryx-agent/{agent_id}" in listed and f"octryx-agent/{foreign}" not in listed
    assert all(model.startswith(("octryx-agent/", "octryx-workflow/")) for model in listed)
    with pytest.raises(openai.NotFoundError) as refused:
        await _client(client, raw).chat.completions.create(model="team-coder",
                                                           messages=[{"role": "user", "content": "hi"}])
    assert refused.value.body["code"] == "model_not_found" and calls == []


@pytest.mark.parametrize(("extra", "code"), [
    ({"tools": [{"type": "function", "function": {"name": "f", "parameters": {}}}]}, "tools_not_supported"),
    ({"n": 2}, "n_not_supported"),
    ({"n": "abc"}, "n_not_supported"),
    ({"n": [1]}, "n_not_supported"),
    ({"logprobs": True}, "logprobs_not_supported"),
])
async def test_client_side_features_are_refused_by_name(client, auth_headers, db, monkeypatch, extra, code):
    _workspace, _integration, raw, calls = await _setup(client, auth_headers, db, monkeypatch)
    with pytest.raises(openai.BadRequestError) as refused:
        await _client(client, raw).chat.completions.create(
            model="octryx-agent/agent-0001", messages=[{"role": "user", "content": "hi"}], **extra)
    assert refused.value.body["code"] == code and calls == []


async def test_a_run_past_the_wait_limit_names_its_invocation(client, auth_headers, db, monkeypatch):
    _workspace, _integration, raw, _calls = await _setup(client, auth_headers, db, monkeypatch)
    scripted_starts(monkeypatch, {})
    monkeypatch.setattr(openai_compat, "WAIT_SECONDS", 0.0)
    with pytest.raises(openai.APIStatusError) as pending:
        await _client(client, raw).chat.completions.create(model="octryx-agent/agent-0001",
                                                           messages=[{"role": "user", "content": "hi"}])
    assert pending.value.status_code == 424
    assert pending.value.body["code"] == "invocation_pending" and pending.value.body["invocation_id"]


async def test_a_retry_with_the_same_idempotency_key_starts_the_work_once(client, auth_headers, db, monkeypatch):
    _workspace, _integration, raw, calls = await _setup(client, auth_headers, db, monkeypatch)
    for _attempt in range(2):
        answer = await _client(client, raw).chat.completions.create(
            model="octryx-agent/agent-0001", messages=[{"role": "user", "content": "When?"}],
            extra_headers={"Idempotency-Key": "order-portal-0001"})
        assert answer.choices[0].message.content == ANSWER
    assert len(calls) == 1


async def test_a_thread_continues_in_the_same_session(client, auth_headers, db, monkeypatch):
    workspace_id, _integration, raw, calls = await _setup(client, auth_headers, db, monkeypatch)
    first = await _client(client, raw).chat.completions.with_raw_response.create(
        model="octryx-agent/agent-0001", messages=[{"role": "user", "content": "One"}])
    thread = first.headers["x-octryx-thread"]
    await _client(client, raw).chat.completions.create(
        model="octryx-agent/agent-0001", messages=[{"role": "user", "content": "One"},
                                                   {"role": "assistant", "content": ANSWER},
                                                   {"role": "user", "content": "Two"}],
        extra_headers={"x-octryx-thread": thread})
    assert calls[-1][2]["prompt"] == "Two"
    with pytest.raises(openai.NotFoundError):
        await _client(client, raw).chat.completions.create(
            model="octryx-agent/agent-0001", messages=[{"role": "user", "content": "x"}],
            extra_headers={"x-octryx-thread": str(uuid.uuid4())})


async def test_an_unbound_key_names_no_models(client, auth_headers, db):
    from sqlalchemy import select

    from app.models import User
    from tests.services.auth.api_key_support import key_headers

    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    headers = await key_headers(db, admin.id, ["read"])
    response = await client.get("/api/v1/openai/v1/models", headers=headers)
    assert response.status_code == 400 and response.json()["error"]["code"] == "workspace_bound_key_required"
