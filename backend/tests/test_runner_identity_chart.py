"""The runner volume is exclusive to a single launcher. Never expose it to agent tools."""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not shutil.which("helm"), reason="Helm is unavailable")


def render(settings):
    return subprocess.run(
        ["helm", "template", "test", "deployment/helm/octryx", "-f", "deployment/helm/values.example.yaml",
         "--set", "runners.enabled=true,images.runner.repository=example.test/runner," + settings,
         "--show-only", "templates/runners.yaml"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )


def test_identity_mount_is_launcher_only():
    result = render("runners.splitNonRoot=true,runners.identityClaim=private-runner")
    assert result.returncode == 0, result.stderr
    spec = next(doc["spec"] for doc in yaml.safe_load_all(result.stdout)
                if doc["kind"] == "Deployment" and doc["metadata"]["name"].endswith("-runner"))
    assert spec["strategy"]["type"] == "Recreate"
    pod = spec["template"]["spec"]
    assert pod["securityContext"]["fsGroupChangePolicy"] == "OnRootMismatch"
    mounts = [c["name"] for c in pod["containers"] + pod["initContainers"]
              if any(m["name"] == "identity" for m in c.get("volumeMounts", []))]
    assert mounts == ["runner"]
    volumes = {v["name"]: v for v in pod["volumes"]}
    assert volumes["identity"]["persistentVolumeClaim"]["claimName"] == "private-runner"
    assert "emptyDir" in volumes["workspace"] and "emptyDir" in volumes["state"]
    assert "OCTRYX_RUNNER_IDENTITY_DIR" not in render("runners.splitNonRoot=true").stdout


@pytest.mark.parametrize("settings", ["runners.splitNonRoot=false", "runners.splitNonRoot=true,runners.replicas=2"])
def test_unsafe_identity_sharing_is_rejected(settings):
    result = render("runners.identityClaim=private-runner," + settings)
    assert result.returncode != 0 and "identityClaim" in result.stderr


def test_split_scratch_cleanup_keeps_only_the_managed_mount(tmp_path):
    import runpy

    clean = runpy.run_path(str(ROOT / "docker/runner/split.py"))["clean_scratch"]
    scratch = tmp_path / "scratch"
    (scratch / "agent-home").mkdir(parents=True)
    (scratch / "profile").mkdir()
    (scratch / "profile" / "data").write_text("temporary")
    (scratch / "file").touch()
    other = tmp_path / "other"
    other.mkdir()
    (scratch / "link").symlink_to(other)
    assert clean(scratch) == 0
    assert list(scratch.iterdir()) == [scratch / "agent-home"]
    assert other.exists()
    (scratch / "home").mkdir()
    (scratch / "temporary").touch()
    assert clean(scratch, shared=True) == 0
    assert {p.name for p in scratch.iterdir()} == {"agent-home", "home"}
