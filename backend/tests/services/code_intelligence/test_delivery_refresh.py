"""Rollbacks and independent CI/monitoring channels across immutable repository snapshots."""

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.services.code_intelligence import delivery_live, storage_runtime
from app.services.code_intelligence.delivery_build import sign_build
from app.services.code_intelligence.delivery_trace import Observation
from scripts.publish_delivery_evidence import publish


def test_rebuild_and_rollback(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    now = datetime.now(UTC)
    done = (now - timedelta(minutes=1)).isoformat()
    old, new, head, revision = (x * 40 for x in "abcd")
    image = "sha256:" + "1" * 64
    scope = dict(workspace_id="space", source_repository="service", deployment_repository="ops",
                 environment="test", component="batch")
    binding = dict(job_uid="job", completed_at=done, runtime_digest=image)
    facts = dict(**binding, job_status="completed", observed_at=now.isoformat(), desired_version="v1",
                 observed_version="v1", observed_digest=image, desired_digest=image, sync_status="Synced",
                 deployment_revision=old)
    base = Observation(**scope, **facts, source_revision=head, manifest="app.yaml", history_incomplete=False,
                       links=[dict(revision=old, source_commit=head, digest=image, version="v1")])
    folder = delivery_live.watch_directory(tmp_path, scope)
    folder.mkdir(parents=True)
    key = Ed25519PrivateKey.generate()
    pem = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    config = dict(application="app", argo_namespace="control", namespace="target", parameter="tag",
                  digest_parameter="digest", version_parameter="version")
    policy = dict(scope=scope, channel="kubernetes", refresh=config, source_tag="short", image_repository="org/app",
                  public_key=pem.decode(), measurement_feed=True, binding=binding, change_commit=head,
                  checks=[dict(id="latency", kind="outcome", change_commit=head, source="monitor", window_seconds=60,
                               unit="ms", min=0, max=200)])
    (folder / "policy.json").write_text(json.dumps(policy))
    latest = dict(facts, source_tag="short", deployment_revision=new)
    monkeypatch.setattr(delivery_live, "read_channel", lambda _: ([latest], "1"))
    raw = json.dumps(dict(kind="Application", metadata=dict(namespace="control", name="app"),
                          spec=dict(destination=dict(namespace="target", server="https://kubernetes.default.svc"),
                                    source=dict(helm=dict(parameters=[dict(name=k, value=v) for k, v in
                                                                      zip(("tag", "digest", "version"),
                                                                          ("short", image, "v1"), strict=True)])))))
    for rev in (old, new):
        path = tmp_path / "ops" / "space" / "ops" / rev / "app.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(raw)

    def read(deploy=new, source=head, checksum=hashlib.sha256(raw.encode()).hexdigest()):
        return delivery_live.read_trace(tmp_path, base, {head}, (source, deploy, checksum))

    assert read(old)["status"] == "watch_unavailable"
    assert read(checksum="bad")["status"] == "revision_mismatch"
    assert read()["refreshed"] and read()["history_incomplete"]
    assert read(source=revision)["status"] == "revision_mismatch"
    signed = sign_build(key, source_repository="service", image_repository="org/app", digest=image, commit=head)
    with pytest.raises(ValueError):
        publish(folder, signed, digest="sha256:" + "2" * 64)
    publish(folder, signed, digest=image)
    publish(folder, signed, digest=image)
    assert read(source=revision)["build"]["status"] == "verified"
    sample = dict(id="latency", change_commit=head, binding=binding, source="monitor", observed_at=now.isoformat(),
                  unit="ms", value=150)
    with pytest.raises(ValueError):
        publish(folder, dict(scope=dict(scope, workspace_id="other"), samples=[sample]))
    publish(folder, dict(scope=scope, samples=[sample]))
    assert read()["effect_verified"]
    with pytest.raises(ValueError):
        publish(folder, dict(scope=scope, samples=[sample, sample]))
    failed = dict(sample, observed_at=(now + timedelta(microseconds=1)).isoformat(), value=250)
    publish(folder, dict(scope=scope, samples=[failed]))
    with pytest.raises(ValueError):
        publish(folder, dict(scope=scope, samples=[sample]))
    rotated = Ed25519PrivateKey.generate()
    policy["public_key"] = rotated.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    (folder / "policy.json").write_text(json.dumps(policy))
    assert read()["build"]["status"] == "unverified"
    publish(folder, sign_build(rotated, source_repository="service", image_repository="org/app",
                               digest=image, commit=head), digest=image)
    assert read()["build"]["status"] == "verified"
    assert read()["effect_status"] == "failed"
    policy["execution"] = dict(commit=head, status="reported_success", change_id="receipt")
    (folder / "policy.json").write_text(json.dumps(policy))
    latest["job_uid"] = "rerun"
    publish(folder, dict(scope=scope, samples=[dict(sample, binding=dict(binding, job_uid="rerun"))]))
    assert not read()["effect_verified"]
    latest["deployment_revision"] = old
    assert read(old)["deployment_revision"] == old
    assert read()["status"] == "revision_mismatch"
    assert base.deployment_revision == old
