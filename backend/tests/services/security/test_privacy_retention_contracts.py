from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import DeletionRequest, Message, Project, Session, ToolCall, TurnTrace, UsageEvent, User
from app.models.integration import Invocation
from app.services.privacy.service import process_pending_deletion_requests


@pytest.mark.asyncio
async def test_user_deletion_removes_session_sensitive_records(db):
    target_user = User(
        id=str(uuid.uuid4()),
        username=f"privacy-target-{uuid.uuid4().hex[:8]}",
        email=f"privacy-target-{uuid.uuid4().hex[:8]}@example.com",
        password_hash="hashed",
        display_name="Privacy Target",
    )
    db.add(target_user)
    await db.flush()

    session = Session(user_id=target_user.id, agent_type="diagnosis", status="active")
    db.add(session)
    await db.flush()

    message = Message(
        session_id=session.id,
        role="user",
        content="Sensitive enterprise prompt",
        tool_calls=[{"name": "secret_lookup"}],
        tool_results=[{"value": "sensitive"}],
    )
    db.add(message)
    await db.flush()

    db.add_all(
        [
            ToolCall(
                session_id=session.id,
                message_id=message.id,
                tool_name="read_file",
                parameters={"path": "secret.txt"},
                result={"content": "secret"},
            ),
            TurnTrace(
                session_id=session.id,
                message_id=message.id,
                provider="test",
                model="test-model",
                input_messages_json=[{"content": "secret"}],
                raw_output={"content": "secret"},
            ),
            UsageEvent(
                session_id=session.id,
                user_id=target_user.id,
                provider="test",
                model="test-model",
                tokens_in=1,
                tokens_out=1,
            ),
            Invocation(project_id=(await db.execute(select(Project.id).limit(1))).scalar_one(),
                       requested_by_user_id=target_user.id, session_id=session.id, target_kind="agent",
                       target_key="agent-0001", input={"prompt": "Sensitive request"}, status="succeeded"),
            DeletionRequest(
                requested_by=target_user.id,
                target_user_id=target_user.id,
                reason="privacy contract test",
            ),
        ]
    )
    await db.commit()

    async def fake_export_user_data(*_args, **_kwargs):
        return None

    processed = await process_pending_deletion_requests(db, export_user_data_func=fake_export_user_data)

    assert processed == 1
    assert (await db.execute(select(Session).where(Session.id == session.id))).scalar_one_or_none() is None
    assert (await db.execute(select(Message).where(Message.id == message.id))).scalar_one_or_none() is None
    assert (await db.execute(select(ToolCall).where(ToolCall.session_id == session.id))).scalars().all() == []
    assert (await db.execute(select(TurnTrace).where(TurnTrace.session_id == session.id))).scalars().all() == []
    assert (await db.execute(select(UsageEvent).where(UsageEvent.user_id == target_user.id))).scalars().all() == []
    assert (await db.execute(select(Invocation).where(
        Invocation.requested_by_user_id == target_user.id))).scalars().all() == []

    updated_user = (await db.execute(select(User).where(User.id == target_user.id))).scalar_one()
    assert updated_user.is_active is False
    assert updated_user.username.startswith("deleted-user-")
    assert updated_user.email.startswith("deleted+")


@pytest.mark.asyncio
async def test_user_deletion_removes_their_personal_memory_in_every_state(db):
    from app.models import KnowledgeMemoryItem

    target = User(id=str(uuid.uuid4()), username=f"privacy-mem-{uuid.uuid4().hex[:8]}",
                  email=f"privacy-mem-{uuid.uuid4().hex[:8]}@example.com", password_hash="hashed")
    db.add(target)
    await db.flush()
    project_id = (await db.execute(select(Project.id).limit(1))).scalar_one()

    def item(state: str, scope: str = "user", owner: str | None = None) -> KnowledgeMemoryItem:
        return KnowledgeMemoryItem(project_id=project_id, scope=scope, owner_user_id=owner, item_class="personal",
                                   author_class="human_stated", state=state, text=f"demo-shop note ({state})",
                                   author_user_id=target.id)

    personal = [item(state, owner=target.id) for state in ("observed", "confirmed", "proposed", "forgotten")]
    shared = item("confirmed", scope="workspace")
    db.add_all([*personal, shared, DeletionRequest(requested_by=target.id, target_user_id=target.id,
                                                   reason="privacy contract test")])
    await db.commit()

    async def fake_export_user_data(*_args, **_kwargs):
        return None

    assert await process_pending_deletion_requests(db, export_user_data_func=fake_export_user_data) == 1

    left = (await db.execute(select(KnowledgeMemoryItem.id, KnowledgeMemoryItem.owner_user_id).where(
        KnowledgeMemoryItem.project_id == project_id, KnowledgeMemoryItem.author_user_id == target.id))).all()
    assert [row.id for row in left] == [shared.id]  # a Workspace row they wrote stays Workspace knowledge
