"""A Jira write is sent once: a redirect, gateway failure or login page is never delivery, and never repeated."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import WorkExternalAction, WorkItem
from app.services.secure_work.jira import jira_state_sync
from app.services.secure_work.sync_policy import SYNC_MODE_EXECUTE
from tests.services.secure_work.test_tracker_recovery import _job
from tests.work_binding_support import unstored_bound_item

BASE = "https://jira.example.com"
ISSUE = "/rest/api/2/issue/T-1"
PATHS = {"transition": f"{ISSUE}/transitions", "labels": ISSUE, "comment": f"{ISSUE}/comment"}
FULL = {"transition": "Done", "labels": ["ready"], "comment_template": "Ready."}


def _login_page(status=200):
    return httpx.Response(status, html="<html>Log in</html>")


class _Jira:
    # Answers one write step with ``answer``; everything a redirect could lead to looks like success.

    def __init__(self, monkeypatch, step=None, answer=None, moved_reads=False):
        self.step, self.answer, self.moved_reads = step, answer, moved_reads
        self.requests: list[tuple[str, str]] = []

        async def connection(*_args):
            return {"jira_url": BASE, "jira_auth_mode": "basic", "jira_username": "u", "jira_password": "p"}, None

        monkeypatch.setattr(jira_state_sync, "work_item_connection_config", connection)
        monkeypatch.setattr(jira_state_sync, "egress_transport", lambda *_a, **_k: httpx.MockTransport(self.handle))

    def handle(self, request):
        path = request.url.path
        self.requests.append((request.method, path))
        if request.method == "GET":
            if path == "/login":
                return _login_page()
            if self.moved_reads and not path.startswith("/moved"):
                return httpx.Response(302, headers={"Location": f"/moved{path}"})
            return httpx.Response(200, json={"transitions": [{"id": "5", "name": "Done", "to": {"name": "Done"}}]})
        if self.step and path == PATHS[self.step]:
            return self.answer
        return httpx.Response(201, json={"id": "9"}) if path.endswith("/comment") else httpx.Response(204)

    @property
    def writes(self):
        return [path for method, path in self.requests if method != "GET"]


async def _sync(**mapping):
    return await jira_state_sync.execute_jira_state_sync(
        None, item=unstored_bound_item(source_key="T-1"),
        workflow=SimpleNamespace(sync_policy_json={"sync_mode": SYNC_MODE_EXECUTE}),
        preview={"to_state": "done", "jira_sync_preview": {"sync_back": True, **mapping}},
    )


def _redirect(status, location):
    return httpx.Response(status, headers={"Location": location})


@pytest.mark.parametrize("answer", [
    _redirect(307, "/elsewhere"), _redirect(308, "/elsewhere"), _redirect(302, "/login"), _redirect(303, "/login"),
    httpx.Response(502), _login_page(),
], ids=["307", "308", "302-login", "303-login", "502", "login-page"])
@pytest.mark.parametrize("step", ["transition", "labels", "comment"])
async def test_an_unconfirmed_write_is_sent_once_and_stops_the_sync(monkeypatch, step, answer):
    jira = _Jira(monkeypatch, step, answer)
    with pytest.raises(HTTPException) as unconfirmed:
        await _sync(**FULL)
    assert (unconfirmed.value.status_code, unconfirmed.value.detail["code"]) == (502, "external_action_uncertain")
    order = list(PATHS.values())
    assert jira.writes == order[:order.index(PATHS[step]) + 1], "one attempt, and nothing after it"
    assert ("GET", "/login") not in jira.requests


@pytest.mark.parametrize("mapping", [{"labels": ["ready"]}, {"comment_template": "Ready."}], ids=["labels", "comment"])
async def test_a_mapping_without_transition_has_the_same_boundary(monkeypatch, mapping):
    step = "labels" if "labels" in mapping else "comment"
    jira = _Jira(monkeypatch, step, _redirect(307, "/elsewhere"))
    with pytest.raises(HTTPException) as unconfirmed:
        await _sync(**mapping)
    assert unconfirmed.value.detail["code"] == "external_action_uncertain"
    assert jira.writes == [PATHS[step]]


async def test_reads_still_follow_redirects_and_confirmed_writes_succeed(monkeypatch):
    jira = _Jira(monkeypatch, moved_reads=True)
    result = await _sync(**FULL)
    assert (result["executed"], result["labels_applied"], result["comment_posted"]) == (True, ["ready"], True)
    assert jira.writes == list(PATHS.values())
    assert ("GET", f"/moved{PATHS['transition']}") in jira.requests


async def test_refused_labels_and_comment_still_do_not_undo_the_transition(monkeypatch):
    _Jira(monkeypatch, "labels", httpx.Response(400))
    assert (await _sync(**FULL))["labels_failed"] is True
    _Jira(monkeypatch, "comment", httpx.Response(403))
    result = await _sync(**FULL)
    assert (result["executed"], result["comment_posted"]) == (True, False)


@pytest.mark.parametrize(("answer", "evidence"), [
    (_redirect(307, "/elsewhere"), "unconfirmed"), (_login_page(), "sending"),
], ids=["307", "login-page"])
async def test_the_action_awaits_reconciliation_and_is_not_retried(db, monkeypatch, answer, evidence):
    jira = _Jira(monkeypatch, "comment", answer)
    apply = await _job(db, monkeypatch, jira_state_sync.execute_jira_state_sync)
    with pytest.raises(HTTPException) as lost:
        await apply()
    await db.rollback()
    with pytest.raises(HTTPException) as retry:
        await apply()
    await db.rollback()
    [action] = (await db.scalars(select(WorkExternalAction))).all()
    assert (action.state, action.receipt["steps"]) == ("uncertain", {"comment": evidence})
    assert lost.value.detail["action_id"] == retry.value.detail["action_id"] == action.id
    assert jira.writes == [PATHS["comment"]]
    item = await db.scalar(select(WorkItem).where(WorkItem.source_key == "T-1"))
    assert item.work_state == "intake"
