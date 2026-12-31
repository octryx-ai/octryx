"""Bind a developer checkout to the existing Bitbucket Data Center source."""

import uuid

import pytest

from app.services.knowledge.sources.repository_snapshot import binding
from app.services.knowledge.sources.repository_snapshot.binding import bind_session_repository, repository_connector
from app.services.knowledge.sources.repository_snapshot.policy import set_local_snapshots_allowed
from app.services.knowledge.sources.repository_snapshot.remote import parse_remote, snapshot_connector_key
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.mcp_claude_code_parity_support import _gateway_session

HEAD = "b26f235250627a235a2974a22f2317dbef27338d"
REMOTE = "https://github.com/example-org/server-config.git"


async def _bound(db):
    workspace_id = await seed_workspace(db)
    member_id = await seed_member(db, workspace_id=workspace_id, role="member")
    admin_id = await seed_member(db, workspace_id=workspace_id, role="admin")
    await set_local_snapshots_allowed(db, workspace_id, allowed=True, actor_id=admin_id)
    await db.commit()
    session = await _gateway_session(db, member_id, workspace_id, str(uuid.uuid4()))
    bound = await bind_session_repository(
        db, session=session, user_id=member_id, workspace_id=workspace_id,
        payload={"remote_url": REMOTE, "head_commit": HEAD, "head_dirty": True, "head_pushed": False,
                 "branch": "main"},
    )
    await db.commit()
    return workspace_id, member_id, admin_id, session, bound


@pytest.mark.parametrize("concurrent", [False, True])
async def test_datacenter_clone_uses_existing_remote_source_without_snapshot_upload(db, monkeypatch, concurrent):
    workspace, member, _, session, bound = await _bound(db)
    source = await repository_connector(db, workspace, bound["binding"]["connector_key"])
    base = "https://git.example.org/bitbucket"
    clone = f"{base}/scm/core/app.git"
    web = f"{base}/projects/CORE/repos/app"
    source.connector_key = snapshot_connector_key(parse_remote(clone))
    source.scope = {"fetch_mode": "remote_git", "host": "bitbucket_datacenter", "host_base": base, "remote": web}
    await db.commit()
    if concurrent:
        # Simulate an empty initial read, then let the unique constraint and real re-read resolve the race.
        lookup = binding._connector_for_remote

        async def stale_once(*args):
            monkeypatch.setattr(binding, "_connector_for_remote", lookup)
            return None

        monkeypatch.setattr(binding, "_connector_for_remote", stale_once)
    result = await bind_session_repository(
        db, session=session, user_id=member, workspace_id=workspace,
        payload={"remote_url": clone, "head_commit": HEAD, "head_pushed": True},
    )
    assert result["binding"]["connector_key"] == source.connector_key
    assert result["snapshot"] == {"state": "denied", "reason": "repository_source_is_remote"}
    assert session.metadata_["repository_binding"]["connector_id"] == source.id
    assert session.metadata_["repository_binding"]["remote"] == clone.removesuffix(".git")
    assert source.scope["fetch_mode"] == "remote_git"


@pytest.mark.parametrize("allowed", [False, True])
async def test_datacenter_key_collision_cannot_bind_a_different_host(db, allowed):
    workspace, member, admin, session, bound = await _bound(db)
    await set_local_snapshots_allowed(db, workspace, allowed=allowed, actor_id=admin)
    source = await repository_connector(db, workspace, bound["binding"]["connector_key"])
    clone = "https://other.example.org/bitbucket/scm/core/app.git"
    source.connector_key = snapshot_connector_key(parse_remote(clone))
    source.scope = {"fetch_mode": "remote_git", "host": "bitbucket_datacenter",
                    "host_base": "https://git.example.org/bitbucket",
                    "remote": "https://git.example.org/bitbucket/projects/CORE/repos/app"}
    await db.commit()
    previous = dict(session.metadata_)
    result = await bind_session_repository(
        db, session=session, user_id=member, workspace_id=workspace,
        payload={"remote_url": clone, "head_commit": HEAD},
    )
    assert result.reason == "repository_connector_key_conflict"
    assert session.metadata_ == previous
    assert await repository_connector(db, workspace, source.connector_key) is source
