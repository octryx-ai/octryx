"""Package origins are checked before dependency installation, including in a clean checkout."""

import base64
import runpy
from pathlib import Path

import pytest

CHECK = runpy.run_path(str(Path(__file__).resolve().parents[3] / "scripts" / "check_package_sources.py"))


def test_repository_locks():
    CHECK["main"]()


@pytest.mark.parametrize("url", ["http://registry.npmjs.org/a", "https://mirror.invalid/a", "file:local"])
def test_non_registry_tarball_is_refused(url):
    package = {"resolved": url, "integrity": "sha512-" + base64.b64encode(bytes(64)).decode()}
    with pytest.raises(ValueError):
        CHECK["check_npm"]({"lockfileVersion": 3, "packages": {"": {}, "a": package}})


def test_weak_integrity_is_refused():
    package = {"resolved": "https://registry.npmjs.org/a", "integrity": "sha512-AAAA"}
    with pytest.raises(ValueError):
        CHECK["check_npm"]({"lockfileVersion": 3, "packages": {"": {}, "a": package}})


@pytest.mark.parametrize("source", [{"editable": "../external"}, {"registry": "https://mirror.invalid/simple"}])
def test_unlisted_python_source_is_refused(source):
    project = {"project": {"name": "app"}, "tool": {"uv": {"sources": {}}}}
    with pytest.raises(ValueError):
        CHECK["check_python"]({"package": [{"name": "other", "source": source}]}, project)


def test_managed_images_and_actions_are_immutable():
    import re

    import yaml

    root = CHECK["ROOT"]
    compose = yaml.safe_load((root / "docker-compose.yml").read_text())
    for name, service in compose["services"].items():
        if "build" not in service:
            assert re.search(r"@sha256:[a-f0-9]{64}\}?$", service["image"]), name
    images = yaml.safe_load((root / "deployment/helm/octryx/values.yaml").read_text())["images"]
    for name, image in images.items():
        if image.get("repository"):
            assert re.fullmatch("sha256:[a-f0-9]{64}", image["digest"]), name
    for service, key in (("postgres", "postgres"), ("litellm", "litellm"), ("runner-gateway", "runnerGateway")):
        assert compose["services"][service]["image"].endswith("@" + images[key]["digest"])
    actions = (root / ".github/workflows/regression.yml").read_text()
    refs = re.findall(r"uses: (\S+)", actions)
    assert refs and all(re.fullmatch(r"actions/[\w-]+@[a-f0-9]{40}", ref) for ref in refs)


def test_auxiliary_python_installs_are_hash_locked():
    import re

    root = CHECK["ROOT"]
    for folder in ("docker/runner", "plugins/mail-inbox/bridge"):
        directory = root / folder
        assert "--require-hashes -r" in (directory / "Dockerfile").read_text()
        pinned = (directory / "requirements.txt").read_text().replace("\\\n", " ")
        lines = [line for line in pinned.splitlines() if line and not line.startswith("#")]
        assert lines
        for line in lines:
            assert re.match(r"[\w.-]+==[\w.]+", line)
            assert re.search(r"--hash=sha256:[a-f0-9]{64}\b", line)
        for requirement in (directory / "requirements.in").read_text().splitlines():
            assert any(line.split()[0] == requirement for line in lines)
