"""A handover asks the project access rules and the nudge owner directly, not the agent board or the attention queue."""

from __future__ import annotations

import asyncio

import pytest

from app.models import User, UserProject
from app.services.agent_gateway.engine_policy import effective_engine
from app.services.attention_nudges import user_stream_manager
from app.services.session.handovers import HandoverError, hand_over
from tests.devices.device_support import chat_session
from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges
from tests.policy_engine_support import make_user

SESSION = "app.services.session"
REMOVED_TARGETS = ("app.services.agent_board", "app.services.attention")


@pytest.fixture(scope="module")
def session_edges() -> set[str]:
    packages = {SESSION, *REMOVED_TARGETS}
    chosen = {path: text for path, text in app_sources().items()
              if package_of(path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")) in packages}
    index = index_sources(chosen)
    assert {package_of(module) for module in index.app_modules} == packages
    graph, _private = python_edges(index)
    return graph[SESSION]


@pytest.mark.parametrize("target", REMOVED_TARGETS)
def test_the_session_package_does_not_import(session_edges, target):
    assert target not in session_edges


async def _with_role(db, project_id: str, role: str) -> User:
    user = await db.get(User, await make_user(db, admin=False))
    db.add(UserProject(user_id=user.id, project_id=project_id, role=role))
    await db.flush()
    return user


@pytest.mark.asyncio
@pytest.mark.parametrize(("role", "admitted"), [("admin", True), ("owner", True), ("member", False)])
async def test_the_stored_workspace_role_decides_who_puts_an_absent_persons_session_into_the_pool(db, role, admitted):
    holder = await db.get(User, await make_user(db, admin=False))
    thread = await chat_session(db, holder)
    other = await _with_role(db, thread.project_id, role)
    if admitted:
        entry = await hand_over(db, engine_of=effective_engine, user=other, session_id=thread.id)
        assert (entry.source, entry.from_user_id, entry.to_user_id) == ("admin", holder.id, None)
        return
    with pytest.raises(HandoverError) as refused:
        await hand_over(db, engine_of=effective_engine, user=other, session_id=thread.id)
    assert (refused.value.code, refused.value.status_code) == ("not_holder", 403)


@pytest.mark.asyncio
async def test_the_receiver_is_nudged_only_once_the_handover_is_committed(db, monkeypatch):
    sent = []

    async def publish(user_id, payload):
        sent.append((user_id, payload))

    monkeypatch.setattr(user_stream_manager, "publish", publish)
    holder = await db.get(User, await make_user(db, admin=False))
    thread = await chat_session(db, holder)
    receiver = await _with_role(db, thread.project_id, "member")
    receiver_id = receiver.id
    await hand_over(db, engine_of=effective_engine, user=holder, session_id=thread.id, to_user_id=receiver_id)
    await asyncio.sleep(0)
    assert sent == []
    await db.commit()
    await asyncio.sleep(0)
    assert sent == [(receiver_id, {"event": "handover_requested"})]
