"""Web routers use public owners of ``app.web``; those owners never import the private helper package back."""

from __future__ import annotations

import importlib
import uuid

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.models import Approval, Session, User
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

HELPERS = "app.web._helpers"


def _contract(name: str):
    return importlib.import_module(f"app.web.{name}")


def _request(**headers: str) -> Request:
    raw = [(name.encode(), value.encode()) for name, value in headers.items()]
    return Request({"type": "http", "method": "POST", "scheme": "http", "path": "/", "query_string": b"",
                    "server": ("testserver", 80), "headers": [(b"host", b"testserver"), *raw]})


async def _person(db) -> User:
    suffix = uuid.uuid4().hex[:8]
    user = User(username=f"web-{suffix}", email=f"web-{suffix}@example.invalid", password_hash="x", is_active=True)
    db.add(user)
    await db.flush()
    return user


async def _thread(db, user: User, **values) -> Session:
    session = Session(id=str(uuid.uuid4()), user_id=user.id, agent_type="diagnosis",
                      **{"status": "active", "metadata_": {"title": "A thread"}, **values})
    db.add(session)
    await db.flush()
    return session


def test_no_package_of_the_web_layer_reaches_the_private_helpers():
    sources = {path: text for path, text in app_sources().items() if path.startswith("app/web/")}
    graph, private = python_edges(index_sources(sources))
    routers = {edge for edge in private if edge.startswith("private app.web.routers.") and f"-> {HELPERS}" in edge}
    assert routers == set()
    importers = {package for package, targets in graph.items() if HELPERS in targets}
    assert importers == set()
    owners = {edge for edge in private if not edge.startswith(("private app.web.routers.", f"private {HELPERS}."))}
    assert owners == set()


async def test_a_thread_is_looked_up_for_its_owner_only(db):
    owner, other = await _person(db), await _person(db)
    thread = await _thread(db, owner)
    lookup = _contract("chat.thread_lookup").get_owned_chat_session
    assert (await lookup(db, session_id=thread.id, user_id=owner.id)).id == thread.id
    for session_id, user in ((thread.id, other), (str(uuid.uuid4()), owner)):
        with pytest.raises(HTTPException) as error:
            await lookup(db, session_id=session_id, user_id=user.id)
        assert (error.value.status_code, error.value.detail) == (404, "Session not found")


async def test_the_archived_page_lists_only_the_callers_visible_archived_threads(db, auth_user):
    other = await _person(db)
    mine = await _thread(db, auth_user, status="archived")
    await _thread(db, auth_user)
    await _thread(db, other, status="archived")
    build = _contract("chat.thread_group_page").build_archived_thread_page
    page = await build(db, user=auth_user, offset=0, limit=50)
    assert [thread["id"] for thread in page["threads"]] == [mine.id]
    assert (page["total"], page["nextOffset"], page["hasMore"]) == (1, 1, False)
    hidden = await build(db, user=other, offset=0, limit=50)
    assert hidden == {"total": 0, "threads": [], "nextOffset": 0, "hasMore": False}


async def test_session_approvals_belong_to_the_one_session_and_name_the_decider(db):
    owner = await _person(db)
    thread, elsewhere = await _thread(db, owner), await _thread(db, owner)
    for session in (thread, elsewhere):
        db.add(Approval(requested_by=owner.id, session_id=session.id, action="tool:shell", status="approved",
                        approved_by=owner.id))
    await db.flush()
    approvals = _contract("chat.approvals")
    [card] = await approvals.load_session_approvals(db, thread.id)
    assert (card["sessionId"], card["approvedByName"]) == (thread.id, owner.username)
    # An approval without a stored change preview is no workspace change.
    assert approvals.serialize_workspace_changes([card]) == []


@pytest.mark.parametrize(("headers", "require_headers", "detail"), [
    ({"origin": "https://foreign.example"}, False, "Cross-site request blocked"),
    ({"referer": "https://foreign.example/page"}, False, "Cross-site request blocked"),
    ({}, True, "Missing same-origin browser headers"),
])
def test_a_foreign_or_missing_browser_origin_is_refused(headers, require_headers, detail):
    with pytest.raises(HTTPException) as error:
        _contract("browser_origin").validate_browser_origin_headers(
            _request(**headers), require_headers=require_headers)
    assert (error.value.status_code, error.value.detail) == (403, detail)


async def test_the_page_guard_separates_a_missing_login_from_a_missing_role(db):
    from app.services.auth.tokens import create_access_token

    guard = _contract("page_admin_guard")
    with pytest.raises(guard.LoginRequiredError):
        await guard.require_page_admin(_request(), db)
    member = await _person(db)
    with pytest.raises(HTTPException) as error:
        await guard.require_page_admin(_request(authorization=f"Bearer {create_access_token(member.id)}"), db)
    assert (error.value.status_code, error.value.detail) == (403, "Admin role required")
