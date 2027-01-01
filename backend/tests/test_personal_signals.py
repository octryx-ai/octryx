"""The companion must not leak a ticket or re-arm a dismissed warning on an ordinary poll."""

import json
from datetime import UTC, datetime

import pytest
from octryx_code_intelligence.delivery_signals import delivery_signals
from sqlalchemy import delete

from app.models import User
from app.models.security.user import UserProject
from app.services.attention.dismissals import dismissible
from app.services.attention.signals import cards, signal_entries
from app.services.code_intelligence import storage_runtime
from app.services.code_intelligence.delivery_trace import install_observations
from tests.services.code_intelligence.work_item_changes_support import (
    HEAD,
    OLD,
    OTHER_HEAD,
    _archive,
    _item,
    _row,
    _seed,
)


@pytest.mark.asyncio
async def test_personal_drift_lifecycle(db, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    workspace, viewer = await _seed(db)
    user = await db.get(User, viewer.id)
    item = await _item(db, workspace)
    item.work_state = "done"
    app = await _archive(db, tmp_path, workspace, "app", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    ops = await _archive(db, tmp_path, workspace, "ops", OTHER_HEAD, {"app.yaml": []})
    now = datetime.now(UTC).isoformat()
    image, actual = ("sha256:" + x * 64 for x in "12")
    row = dict(workspace_id=workspace, source_repository=app.id, deployment_repository=ops.id,
               component="worker", environment="test", manifest="app.yaml", source_revision=HEAD,
               deployment_revision=OTHER_HEAD, desired_digest=image, desired_version="v2",
               observed_at=now, completed_at=now, observed_digest=actual, runtime_digest=actual,
               observed_version="v1", sync_status="OutOfSync", job_status="completed", history_incomplete=True,
               links=[dict(revision=OTHER_HEAD, source_commit=OLD, version="v2", digest=image)])

    async def read(*keys):
        await db.flush()
        install_observations(workspace, json.dumps([row]).encode())
        return await signal_entries(db, user, set(keys), workspace)

    assert not await read()
    item.assignee = user.username
    first, = await read()
    assert first["signal"]["kind"] == "delivery_drift"
    assert "marked complete" in first["text"] and item.title not in repr(first)
    assert dismissible(first["key"])
    row["observed_at"] = datetime.now(UTC).isoformat()
    assert not await read(first["key"])
    row["desired_version"] = "v3"
    row["links"][0]["version"] = "v3"
    assert (await read(first["key"]))[0]["key"] != first["key"]
    ops.is_active = False
    assert not await read()
    ops.is_active = True
    item.assignee = None
    assert not await read()
    item.assignee = f"  {user.email.upper()}  "
    assert (await read())[0]["signal"]["kind"] == "delivery_drift"
    await db.execute(delete(UserProject).where(UserProject.user_id == user.id, UserProject.project_id == workspace))
    assert not await read()


def test_stale_evidence_never_becomes_a_rollout_claim():
    report = dict(work_item_id="x", workspace_id="w", work_item_key="APP-1", commits=[dict(commit=OLD)],
                  delivery_status="historical", delivery=[dict(status="stale")])
    signals = delivery_signals(report, closed=True)
    assert not signals
    report["delivery_status"] = "partial"
    signals = delivery_signals(report, closed=True)
    item, = cards("w", "Test", signals + signals, set())
    assert item["signal"]["kind"] == "delivery_evidence_gap"
    assert not cards("w", "Test", signals, {item["key"]})
    assert cards("other", "Test", signals, {item["key"]})


def test_hidden_cards_do_not_open_new_slots_or_hide_other_kinds():
    changes = [dict(kind="cross_repo_impact", reason="Review the consumer", subject="Change", evidence=[str(i)],
                    version="1", href="/chat?area=work") for i in range(4)]
    changes.append(dict(changes[0], kind="decision_conflict"))
    initial = cards("w", "Workspace", changes, set())
    assert len(initial) == 3
    assert initial[0]["signal"]["kind"] == "decision_conflict"
    assert cards("w", "Workspace", list(reversed(changes)), {c["key"] for c in initial[1:]}) == initial[:1]


@pytest.mark.asyncio
async def test_dismissal_is_personal_and_does_not_suppress_new_evidence(db):
    from app.services.attention.dismissals import dismiss, dismissed_keys

    _, one = await _seed(db)
    _, two = await _seed(db)
    signal = dict(kind="evidence_changed", reason="Review evidence", subject="Update", evidence=["source"],
                  version="1", href="/chat?area=knowledge")
    first, = cards("w", "Workspace", [signal], set())
    await dismiss(db, one, first["key"])
    assert not cards("w", "Workspace", [signal], await dismissed_keys(db, one))
    assert cards("w", "Workspace", [signal], await dismissed_keys(db, two)) == [first]
    assert cards("w", "Workspace", [dict(signal, version="2")], await dismissed_keys(db, one))


@pytest.mark.asyncio
async def test_deferred_queue_never_scans_graph_until_followup(client, auth_user, monkeypatch):
    from unittest.mock import AsyncMock

    from app.api.routes.sessions import attention as routes
    from app.services.attention import service
    from tests.policy_engine_support import bearer

    probe = AsyncMock(return_value=[])
    monkeypatch.setattr(service, "signal_entries", probe)
    monkeypatch.setattr(routes, "signal_entries", probe)
    headers = bearer(auth_user.id)
    queue = await client.get("/api/v1/attention", headers={**headers, "X-Octryx-Defer-Signals": "1"})
    assert queue.status_code == 200 and queue.json()["signals_pending"]
    probe.assert_not_awaited()
    response = await client.get("/api/v1/attention/signals", headers=headers)
    assert response.json() == {"items": [], "count": 0}
    assert "no-store" in response.headers["cache-control"]
    probe.assert_awaited_once()
    assert probe.await_args.args[-1] is None
    legacy = await client.get("/api/v1/attention", headers=headers)
    assert "signals_pending" not in legacy.json() and probe.await_count == 2


@pytest.mark.asyncio
async def test_personal_sources_agree_on_assignment_and_active_claim(db, tmp_path, monkeypatch):
    from datetime import timedelta
    from uuid import uuid4

    from app.models.runtime.work_item_claim import WorkItemClaim
    from app.services.attention.personal import personal_queue
    from app.services.attention.signal_candidates import candidates
    from app.services.attention.signals import _recent
    from app.services.knowledge.access.authorization import authorize_workspace
    from app.time_utils import utc_now

    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    workspace, viewer = await _seed(db)
    user = await db.get(User, viewer.id)
    item = await _item(db, workspace)
    await _archive(db, tmp_path, workspace, "app", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    auth = await authorize_workspace(db, current_user=user, workspace_id=workspace)

    async def check(expected):
        await db.flush()
        _, items = await candidates(db, user, auth, 5)
        assert (item.id in {i.id for i in items}) is expected
        assert (workspace in await _recent(db, user)) is expected
        tasks = (await personal_queue(db, user, workspace))["items"]
        assert (f"task:{item.id}" in {card["id"] for card in tasks}) is expected

    item.assignee = "  " + user.username.upper() + "  "
    await check(True)
    item.assignee = None
    await check(False)
    claim = WorkItemClaim(id=str(uuid4()), project_id=workspace, work_item_id=item.id, holder_kind="user",
                          holder_ref_hash="a" * 24, holder_user_id=user.id, epoch=1, lease_seconds=600,
                          lease_until=utc_now() + timedelta(minutes=10))
    other_workspace, other_user = await _seed(db)
    claim.project_id = other_workspace
    db.add(claim)
    await check(False)
    claim.project_id = workspace
    claim.holder_user_id = other_user.id
    await check(False)
    claim.holder_user_id = user.id
    await check(True)
    claim.lease_until = utc_now() - timedelta(seconds=1)
    await check(False)
    claim.lease_until = utc_now() + timedelta(minutes=10)
    claim.released_at = utc_now()
    await check(False)


@pytest.mark.asyncio
async def test_linked_assignment_requires_matching_platform_and_verified_workspace(db):
    from app.models import UserLinkedAccount
    from app.services.attention.personal import personal_queue
    from app.services.attention.signals import _recent

    workspace, viewer = await _seed(db)
    user = await db.get(User, viewer.id)
    item = await _item(db, workspace)
    item.assignee = "  External  "
    link = UserLinkedAccount(user_id=user.id, platform="jira_server", username="external")
    db.add(link)

    async def check(priority, signal):
        await db.flush()
        tasks = (await personal_queue(db, user, workspace))["items"]
        assert (f"task:{item.id}" in {row["id"] for row in tasks}) is priority
        assert (workspace in await _recent(db, user)) is signal

    await check(True, False)
    link.verification_status = "verified"
    link.verification_json = {"project_id": "another"}
    await check(True, False)
    link.verification_json = {"project_id": workspace}
    await check(True, False)
    link.verification_json = {"project_id": workspace, "via": "search_jira_users", "connections": [item.source_instance]}
    await check(True, True)
    item.source_url = "https://example.atlassian.net/browse/APP-21"
    await check(False, False)
    link.platform = "atlassian"
    link.account_id = item.assignee = "a" * 24
    await check(True, True)
    item.source_type = "github"
    await check(False, False)
    link.platform = "github"
    link.username = item.assignee = "external"
    await check(False, False)
    link.verification_json = dict(link.verification_json, via="search_github_users")
    await check(True, True)
    link.verification_status = "failed"
    await check(False, False)
    await db.delete(link)
    await check(False, False)


@pytest.mark.asyncio
async def test_signal_limits_and_failure_do_not_hide_other_providers(db, tmp_path, monkeypatch):
    from app.services.attention import signal_candidates, signals

    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    workspace, viewer = await _seed(db)
    user = await db.get(User, viewer.id)
    await _archive(db, tmp_path, workspace, "app", HEAD, {"a.py": [_row(OLD, "APP-21")]})

    async def knowledge(*args, **kwargs):
        return [dict(kind="evidence_changed", reason="Check", subject="Update",
                     evidence=["ref"], version="1", href="/chat?area=knowledge")] * 2

    async def failed(*args, **kwargs):
        raise OSError("private detail")

    async def check(reason):
        status = {}
        result = await signal_entries(db, user, set(), workspace, status=status)
        assert status == {"partial": True, "reasons": [reason]}
        assert len(result) == 1 and result[0]["signal"]["kind"] == "evidence_changed"

    monkeypatch.setattr(signals, "knowledge_signals", knowledge)
    monkeypatch.setattr(signal_candidates, "MAX_REPOSITORIES", 0)
    await check("repositories")
    monkeypatch.setattr(signals, "candidates", failed)
    await check("source")
    clock = iter([0, 15])
    monkeypatch.setattr(signals, "monotonic", lambda: next(clock))
    status = {}
    assert not await signal_entries(db, user, set(), workspace, status=status)
    assert status == {"partial": True, "reasons": ["timeout"]}


@pytest.mark.asyncio
async def test_account_lookup_scopes_real_intake_route_and_never_exposes_references(db, monkeypatch, tmp_path):
    from app.models import WorkItemSyncConfig
    from app.services.attention.personal import personal_queue
    from app.services.attention.signal_candidates import candidates
    from app.services.attention.signals import _recent
    from app.services.knowledge.access.authorization import authorize_workspace
    from app.services.linked_accounts import verification
    from app.services.linked_accounts.store import save_account, serialize_account

    workspace, viewer = await _seed(db)
    user = await db.get(User, viewer.id)
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    await _archive(db, tmp_path, workspace, "app", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    auth = await authorize_workspace(db, current_user=user, workspace_id=workspace)
    first = await _item(db, workspace, instance="legacy")
    second = await _item(db, workspace, instance="second")
    first.assignee = second.assignee = user.username
    config = WorkItemSyncConfig(name="Intake", project_id=workspace, source_type="jira", created_by=user.id,
                                source_instance=first.source_instance, connection_id="one")
    db.add(config)
    await db.flush()
    first.sync_config_id = config.id
    link = await save_account(db, user_id=user.id, platform_key="jira_server", identifier=user.username,
                              display_name=None, actor_id=user.id)
    monkeypatch.setattr(verification, "usable_connection_ids", lambda *_: ["one", "two", "offline"])
    accepted = {"one"}

    async def execute(tool, params, context):
        ref = params["connection"]
        if ref == "offline":
            return {"error": "unavailable"}
        return {"users": [{"name": user.username}] if ref in accepted else []}

    async def check(*expected):
        await db.flush()
        tasks = (await personal_queue(db, user, workspace))["items"]
        assert {i["id"] for i in tasks} == {"task:" + item.id for item in expected}
        assert (workspace in await _recent(db, user)) == bool(expected)
        _, found = await candidates(db, user, auth, 5)
        assert {item.id for item in found} == {item.id for item in expected}

    await check()
    await verification.verify_account(db, link, project_id=workspace, actor=user, execute=execute)
    assert link.verification_json["connections"] == ["one"]
    assert "connections" not in serialize_account(link)["verification"]
    await check(first)
    config.connection_id = "two"
    await check()
    second.source_instance = "two"
    accepted.add("two")
    await verification.verify_account(db, link, project_id=workspace, actor=user, execute=execute)
    await check(first, second)
    accepted.clear()
    await verification.verify_account(db, link, project_id=workspace, actor=user, execute=execute)
    assert "connections" not in link.verification_json
    await check()


@pytest.mark.asyncio
async def test_verification_tracks_the_connection_behind_default_and_does_not_follow_a_switch(db, monkeypatch):
    from app.services.attention.signals import _recent
    from app.services.linked_accounts import assignment, verification
    from app.services.linked_accounts.store import save_account
    from app.services.named_connections.routes_model import (
        NAMED_CONNECTIONS_KEY,
        DefaultConnection,
        NamedConnectionRoutes,
    )

    workspace, viewer = await _seed(db)
    user = await db.get(User, viewer.id)
    item = await _item(db, workspace)
    item.source_instance = "first"
    item.assignee = "external"
    link = await save_account(db, user_id=user.id, platform_key="jira_server", identifier="external",
                              display_name=None, actor_id=user.id)
    current = "first"

    async def routes(*args, **kwargs):
        return NamedConnectionRoutes(defaults=(DefaultConnection(current, "jira", "Server"),))

    async def config(*args):
        return {NAMED_CONNECTIONS_KEY: await routes()}

    async def execute(tool, params, context):
        assert params["connection"] == "default"
        return {"users": [{"name": "external"}]}

    monkeypatch.setattr(verification, "get_project_config", config)
    monkeypatch.setattr(verification, "usable_connection_ids", lambda *_: ["default"])
    monkeypatch.setattr(assignment, "workspace_routes", routes)
    await verification.verify_account(db, link, project_id=workspace, actor=user, execute=execute)
    assert link.verification_json["connections"] == ["first"]
    assert workspace in await _recent(db, user)
    item.source_instance = "default"
    await db.flush()
    assert workspace in await _recent(db, user)
    current = "second"
    assert workspace not in await _recent(db, user)
    item.source_instance = "second"
    await db.flush()
    assert workspace not in await _recent(db, user)
