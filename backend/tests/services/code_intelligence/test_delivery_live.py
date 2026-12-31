"""The API only joins observations for the same deployment and its configured watch."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.services.code_intelligence.delivery_live import read_trace, watch_directory
from app.services.code_intelligence.delivery_trace import Observation
from scripts.install_delivery_policy import install


def test_new_observation_and_revision_change(tmp_path):
    import json

    current = datetime.now(UTC)
    old = (current - timedelta(hours=3)).isoformat()
    sha = "a" * 40
    image = "sha256:" + "b" * 64
    scope = dict(workspace_id=str(uuid4()), source_repository="service", deployment_repository="config",
                 environment="test", component="batch")
    facts = dict(observed_at=current.isoformat(), completed_at=old, runtime_digest=image, observed_digest=image,
                 desired_digest=image, observed_version="v2", desired_version="v2", sync_status="Synced",
                 job_status="completed", job_uid="uid", deployment_revision="c" * 40)
    base = Observation(**scope, **dict(facts, observed_at=old), source_revision=sha, manifest="app.yaml",
                       history_incomplete=False, links=[dict(revision="d"*40, digest=image, source_commit=sha,
                                                            version="v2")])
    assert read_trace(tmp_path, base, {sha})["status"] == "stale"
    folder = watch_directory(tmp_path, scope)
    binding = {k: facts[k] for k in ("job_uid", "runtime_digest", "completed_at")}
    policy = dict(scope=scope, image_repository="registry/image", source_tag="build", channel="kubernetes",
                  binding=binding, change_commit=sha, execution=dict(commit=sha, status="reported_success", change_id="v1"))
    with (patch("app.services.code_intelligence.delivery_trace._path", return_value=tmp_path / "snapshot.json"),
          patch("app.services.code_intelligence.delivery_trace._read", return_value=[base])):
        assert install(scope["workspace_id"], policy) == folder.name
        with pytest.raises(ValueError, match="Invalid scope"):
            install(str(uuid4()), policy)
        with pytest.raises(ValueError, match="not referenced"):
            install(scope["workspace_id"], dict(policy, change_commit="f" * 40))
        assert json.loads((folder / "policy.json").read_text()) == policy
    with patch("app.services.code_intelligence.delivery_live.read_channel") as read:
        read.return_value = [dict(facts, source_tag="build")], "1"
        result = read_trace(tmp_path, base, {sha})
        assert result["watch"] == "current" and result["checkout_commit"] == sha
        assert result["build"]["status"] == "unverified" and result["effect_verified"] is False
        assert read_trace(tmp_path, base, {"e" * 40}) is None
        read.return_value = [dict(facts, source_tag="build", job_uid="new-job")], "2"
        assert read_trace(tmp_path, base, {sha})["checkout"] == "unknown"
        read.return_value = [dict(facts, source_tag="drift")], "3"
        assert read_trace(tmp_path, base, {sha})["status"] == "snapshot_changed"
        read.side_effect = PermissionError
        assert read_trace(tmp_path, base, {sha})["status"] == "watch_unavailable"
