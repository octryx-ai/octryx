"""The session contracts of the MCP workflow tools bind every call to its own person, Workspace and connection."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Message, Session, UsageEvent
from app.services.agent_gateway.identity import GatewayIdentity
from app.services.external_shadow_session import create_external_shadow_session
from app.services.gateway_actions.sessions import get_or_create_gateway_session
from app.services.mcp_calling_session import calling_session
from app.services.mcp_external_session_records import (
    SessionTranscript,
    parse_usage_records,
    persist_transcript,
    record_usage_events,
)
from app.services.mcp_governed_knowledge import McpCaller
from app.services.mcp_knowledge_calls import require_external_session_scope
from app.services.mcp_workflow_confirmation import confirms_connection, open_workflow_confirmation
from app.services.mcp_workflow_run_chat import ChatRuns
from app.services.mcp_workflow_run_session import launcher_required, run_refusal
from app.services.workflow_runs.records import WorkflowRunError, new_chat_session, start_run
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_outsider, seed_workspace
from tests.phased_workflow_fixtures import phased_definition, publish_phased
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture

pytestmark = pytest.mark.asyncio


async def _member(db, workspace_id: str):
    return await fetch_user(db, await seed_member(db, workspace_id=workspace_id, role="member"))


def _caller(user, **connection) -> McpCaller:
    return McpCaller(user_id=user.id, grant_id="grant", scopes=("workflow:read",), **connection)


async def test_a_chat_is_the_calling_session_only_for_its_owner_in_its_workspace(db):
    workspace_id, other_workspace = await seed_workspace(db), await seed_workspace(db)
    owner, colleague = await _member(db, workspace_id), await _member(db, workspace_id)
    chat = await new_chat_session(db, owner, workspace_id)
    caller = _caller(owner, chat_session_id=chat.id)

    assert (await calling_session(db, caller, owner, workspace_id)).id == chat.id
    assert await calling_session(db, caller, colleague, workspace_id) is None
    assert await calling_session(db, caller, owner, other_workspace) is None
    assert await calling_session(db, _caller(owner, chat_session_id=str(uuid.uuid4())), owner, workspace_id) is None


async def test_a_launcher_key_opens_no_session_of_another_person_or_workspace(db):
    workspace_id, other_workspace = await seed_workspace(db), await seed_workspace(db)
    owner, colleague = await _member(db, workspace_id), await _member(db, workspace_id)
    key = str(uuid.uuid4())
    gateway = await get_or_create_gateway_session(db, GatewayIdentity(
        user=owner, grant_id="gw", oauth_client_id="octryx", workspace_id=workspace_id, session_key=key,
        work_item_key=""))
    caller = _caller(owner, session_key=key)

    assert (await calling_session(db, caller, owner, workspace_id)).id == gateway.id
    assert await calling_session(db, caller, colleague, workspace_id) is None
    assert await calling_session(db, caller, owner, other_workspace) is None
    assert await calling_session(db, _caller(owner), owner, workspace_id) is None
    # A refused chat never falls back to the launcher session of the same connection.
    foreign_chat = await new_chat_session(db, colleague, workspace_id)
    assert await calling_session(db, replace(caller, chat_session_id=foreign_chat.id), owner, workspace_id) is None


async def test_run_refusals_are_typed_and_never_shared_between_answers():
    changed = launcher_required()
    changed["state"] = "ok"
    assert launcher_required()["state"] == "needs_configuration"
    for status, state in ((401, "denied"), (403, "denied"), (404, "not_found"), (409, "invalid_request")):
        refusal = run_refusal(WorkflowRunError("some_code", "Refused.", status_code=status))
        assert (refusal["state"], refusal["reason"]) == (state, "some_code")


@pytest.mark.usefixtures("scripted_pool")
async def test_a_chat_follows_no_run_of_another_workspace_or_person(db):
    workspace_id, other_workspace = await seed_workspace(db), await seed_workspace(db)
    owner, colleague = await _member(db, workspace_id), await _member(db, workspace_id)
    run = await start_run(db, user=owner, workflow_key=await publish_phased(db, phased_definition()),
                          project_id=workspace_id, session=await new_chat_session(db, owner, workspace_id))
    chat = await new_chat_session(db, colleague, workspace_id)

    theirs = await ChatRuns(colleague, workspace_id).follow(db, chat, run_id=run.id, reference="")
    assert theirs["state"] in {"denied", "not_found"} and "workflow_run" not in theirs
    elsewhere = await ChatRuns(owner, other_workspace).follow(db, chat, run_id=run.id, reference="")
    assert (elsewhere["state"], elsewhere["reason"]) == ("not_found", "unknown_run")
    outsider = await fetch_user(db, await seed_outsider(db))
    assert (await ChatRuns(outsider, workspace_id).without_run(db))["recent_runs"] == []


async def test_a_confirmation_counts_only_for_its_connection_workspace_and_workflow(db):
    workspace_id, other_workspace = await seed_workspace(db), await seed_workspace(db)
    owner = await _member(db, workspace_id)
    caller = _caller(owner, session_key=str(uuid.uuid4()))
    connection = {"caller": caller, "user": owner, "workspace_id": workspace_id}

    first = await open_workflow_confirmation(db, workflow_key="flow-a", **connection)
    assert (await open_workflow_confirmation(db, workflow_key="flow-a", **connection)).session.id == first.session.id
    assert (await open_workflow_confirmation(db, workflow_key="flow-b", **connection)).session.id != first.session.id
    assert await first.latest(db) is None

    assert confirms_connection(first.session, caller=caller, workspace_id=workspace_id)
    assert not confirms_connection(first.session, caller=caller, workspace_id=other_workspace)
    assert not confirms_connection(first.session, caller=replace(caller, session_key=str(uuid.uuid4())),
                                   workspace_id=workspace_id)
    assert not confirms_connection(first.session, caller=replace(caller, session_key=None), workspace_id=workspace_id)
    assert not confirms_connection(None, caller=caller, workspace_id=workspace_id)
    chat = await new_chat_session(db, owner, workspace_id)
    assert not confirms_connection(chat, caller=caller, workspace_id=workspace_id)


async def test_external_session_tools_need_their_own_scope():
    require_external_session_scope("session_ingest", ("session:write",))
    require_external_session_scope("approval_request", ("write",))
    for tool, scopes in (("session_ingest", ("write", "knowledge:read")), ("approval_request", ("session:write",)),
                         ("approval_request", ())):
        with pytest.raises(HTTPException) as refused:
            require_external_session_scope(tool, scopes)
        assert refused.value.status_code == 403


async def test_ingested_usage_belongs_to_the_sessions_owner_and_a_transcript_replaces_only_its_own(db):
    workspace_id = await seed_workspace(db)
    owner = await _member(db, workspace_id)
    sessions: list[Session] = [await create_external_shadow_session(db, user=owner, project_id=workspace_id,
                                                                    grant_id=None) for _ in range(2)]
    [record] = parse_usage_records([{"model": "m", "input_tokens": -5, "output_tokens": 7}, "noise"])
    assert (record.tokens_in, record.tokens_out) == (0, 7)
    [event_id] = await record_usage_events(db, session=sessions[0], client="codex", usage_records=[record])
    await db.flush()
    assert (await db.get(UsageEvent, event_id)).user_id == owner.id

    transcript = SessionTranscript(digest="[USER] hi\n[ASSISTANT] hello", model="m", provider="codex")
    for session in sessions:
        assert await persist_transcript(db, session, transcript, replace=False) == 2
    shorter = replace(transcript, digest="[USER] again")
    assert await persist_transcript(db, sessions[0], shorter, replace=True) == 1
    counts = [len((await db.execute(select(Message).where(Message.session_id == item.id))).scalars().all())
              for item in sessions]
    assert counts == [1, 2]

    for raw in ([{"input_tokens": 1}], [{"model": "m"}] * 51):
        with pytest.raises(HTTPException) as refused:
            parse_usage_records(raw)
        assert refused.value.status_code == 400
