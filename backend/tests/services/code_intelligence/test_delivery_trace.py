"""Trace visibility depends on exact, readable graph snapshots and fresh operator evidence."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from app.services.code_intelligence import storage_runtime
from app.services.code_intelligence.delivery_trace import (
    get_delivery_trace,
    install_observations,
    observed_source_commits,
)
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
async def test_only_bound_snapshots_can_correlate(db, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    workspace, user = await _seed(db)
    await _item(db, workspace)
    app = await _archive(db, tmp_path, workspace, "app", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    ops = await _archive(db, tmp_path, workspace, "ops", OTHER_HEAD, {"config.yaml": []})
    digest = "sha256:" + "1" * 64
    link = dict(revision=OTHER_HEAD, source_commit=OLD, version="v1", digest=digest)
    now = datetime.now(UTC)
    data = dict(
        workspace_id=workspace, source_repository=app.id, deployment_repository=ops.id, component="service",
        source_revision=HEAD, deployment_revision=OTHER_HEAD, manifest="config.yaml", environment="preview",
        observed_at=now.isoformat(), completed_at=now.isoformat(), desired_digest=digest, observed_digest=digest, runtime_digest=digest,
        desired_version="v1", observed_version="v1", links=[link], sync_status="Synced", job_status="completed",
        history_incomplete=False,
    )

    def publish(**changes):
        install_observations(workspace, json.dumps([{**data, **changes}]).encode())

    async def read(*repos, key="APP-21"):
        result = await get_delivery_trace(
            db, user, workspace_id=workspace, repository_ids=[r.id for r in repos], work_item_key=key)
        return result["delivery"]

    assert not await read(app, ops)
    publish()
    assert observed_source_commits(workspace, {app.id, ops.id}) == {app.id: {OLD}}
    assert not observed_source_commits(workspace, {app.id})
    assert not observed_source_commits(workspace, {ops.id})
    result, = await read(app, ops)
    assert result["commit_attribution"] == "manifest_correlated" and result["effect_verified"] is False
    assert not await read(app)
    assert not await read(app, ops, key="APP-22")
    await _assert_statuses(db, user, workspace, data, now)
    for field in ("deployment_revision", "source_revision"):
        publish(**{field: "e" * 40})
        assert not await read(app, ops)
    publish(manifest="unpublished.yaml")
    assert not await read(app, ops)
    publish(links=[link, dict(link, source_commit=HEAD)])
    assert (await read(app, ops))[0]["commit_attribution"] == "ambiguous"
    publish(observed_at=(now - timedelta(hours=1)).isoformat(), completed_at=None, runtime_digest=None)
    assert (await read(app, ops))[0]["status"] == "stale"
    publish(observed_at=(now + timedelta(hours=1)).isoformat())
    assert not await read(app, ops)
    for bad in ({"workspace_id": "other"}, {"manifest": "../x"}, {"raw": "discard"}, {"observed_digest": "v1"}):
        with pytest.raises(ValueError):
            publish(**bad)


async def _assert_statuses(db, user, workspace, data, now):
    repositories = [data["source_repository"], data["deployment_repository"]]

    async def status(*observations):
        install_observations(workspace, json.dumps(observations).encode())
        report = await get_delivery_trace(
            db, user, workspace_id=workspace, repository_ids=repositories, work_item_key="APP-21")
        return report["delivery_status"]

    moved = dict(data, environment="second", deployment_revision="e" * 40)
    assert await status(moved) == "revision_mismatch"
    assert await status(data, moved) == await status(moved, data) == "partial"
    assert await status(data, dict(moved, links=[dict(data["links"][0], source_commit=HEAD)])) == "available"
    assert await status(dict(moved, manifest="hidden.yaml")) == "no_matching_observation"
    stale = dict(data, environment="second", observed_at=(now - timedelta(hours=1)).isoformat(),
                 completed_at=None, runtime_digest=None)
    assert await status(stale) == "historical"
    assert await status(data, stale) == "partial"
