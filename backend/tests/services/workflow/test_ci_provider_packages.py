"""CI readers and the build server come from the installed provider packages; the host alone has neither."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.workflow_runs.platform import ci, ci_states, deploy
from tests.support.provider_install_support import probe

_PROBE = """
import asyncio, sys
from types import SimpleNamespace
from app.services.workflow_runs.platform import ci, ci_states, deploy

run = SimpleNamespace(repository="github:acme/shop", branch="feature/x", context={}, project_id="p")
job = asyncio.run(ci.read_ci_status(None, run, {"job": "deploy"})) if ci_states.build_server() is None else None
result = {
    "readers": sorted(ci_states.ci_providers()),
    "states": {name: bool(ci_states.provider_states(name.lower())) for name in ("BITBUCKET", "GITHUB", "GITLAB", "JENKINS")},
    "server": getattr(ci_states.build_server(), "key", None),
    "job": [job.provider, job.state, job.reason] if job else None,
    "reason": deploy._not_connected(),
    "loaded": sorted(name.rpartition(".")[2] for name in sys.modules
                     if name.startswith("app.services.workflow_runs.platform.") and name.endswith("_ci")),
}
"""


def test_the_host_alone_has_no_reader_no_status_words_and_no_build_server():
    found = probe(_PROBE)
    assert found["readers"] == [] and found["loaded"] == [] and found["server"] is None
    assert not any(found["states"].values())
    assert found["job"] == ["none", "unknown", ci.NO_BUILD_SERVER]
    assert found["reason"] == "the Workspace has no deploy job on a build server connection"


@pytest.mark.parametrize("key", ["bitbucket", "github", "gitlab", "jenkins"])
def test_one_installed_package_adds_only_its_own_part(key):
    found = probe(_PROBE, key)
    assert found["readers"] == [key] and found["loaded"] == [f"{key}_ci"]
    assert [name.lower() for name, known in found["states"].items() if known] == [key]
    assert found["server"] == ("jenkins" if key == "jenkins" else None)


def test_an_unknown_name_of_the_states_module_is_still_an_error():
    for name in ("CI_SUCCEDED", "missing", "_private"):
        with pytest.raises(AttributeError):
            getattr(ci_states, name)


class BuildServer:
    def __init__(self, builds):
        self.builds = builds

    async def list_builds(self, _job, *, limit):
        return self.builds[:limit]

    async def get_test_report(self, _job, _number):
        return {"suites": [{"cases": [{"className": "shop.CartTest", "name": "adds", "status": "PASSED"}]}]}


def _run(head: str = "") -> SimpleNamespace:
    return SimpleNamespace(repository="", branch="", context={"head_sha": head} if head else {}, project_id="p")


@pytest.mark.asyncio
async def test_the_ci_job_is_read_for_the_pushed_commit(monkeypatch):
    client = BuildServer([
        {"build_number": "9", "status": "failed", "commit": "other"},
        {"build_number": "8", "status": "passed", "commit": "abc", "build_url": "https://ci.invalid/8/"}])

    async def connected(_db, _run):
        return client

    monkeypatch.setattr(deploy, "jenkins_client", connected)
    result = await ci.read_ci_status(None, _run("abc"), {"job": "shop"})
    assert (result.provider, result.state, result.url, result.sha) == (
        "jenkins", "succeeded", "https://ci.invalid/8/", "abc")
    assert result.tests is not None
    waiting = await ci.read_ci_status(None, _run("def"), {"job": "shop"})
    assert (waiting.state, waiting.reason) == ("running", "job 'shop' has no build of def yet")


@pytest.mark.asyncio
async def test_a_missing_or_failing_connection_is_an_unknown_state_of_the_build_server(monkeypatch):
    async def missing(_db, _run):
        return None

    async def failing(_db, _run):
        raise RuntimeError("unreachable")

    monkeypatch.setattr(deploy, "jenkins_client", missing)
    result = await ci.read_ci_status(None, _run(), {"job": "shop"})
    assert (result.provider, result.state, result.reason) == (
        "jenkins", "unknown", "no Jenkins connection serves this Workspace")
    monkeypatch.setattr(deploy, "jenkins_client", failing)
    result = await ci.read_ci_status(None, _run(), {"job": "shop"})
    assert (result.provider, result.state, result.reason) == ("jenkins", "unknown", "RuntimeError: unreachable")
