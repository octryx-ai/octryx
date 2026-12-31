"""Connector contracts of the pull request refresh: access refusals, Cloud and GitHub reads, the Git environment."""

from __future__ import annotations

import httpx
import pytest

from app.connector_packs.bitbucket.pull_requests import BitbucketCloudHost
from app.connector_packs.github.pull_requests import GitHubHost
from app.services.git_credentials.bitbucket import git_fetch_environment, required_git_environment
from app.services.pull_request_hosts.target import HostTarget
from app.tools.bitbucket_impl import _bitbucket_cloud
from app.tools.bitbucket_impl.cloud_errors import CloudApiError
from app.tools.bitbucket_impl.repository_access import bitbucket_access_refusal
from app.tools.connectors import github_pull_request_reads
from app.tools.connectors.repository_access import github_access_refusal
from app.tools.context import ToolContext

SHA = "c" * 40
TOKEN = "token-value"  # gitleaks:allow
SERVER = {"bitbucket_url": "https://bb.example.test", "bitbucket_auth_mode": "bearer_pat", "bitbucket_token": TOKEN,
          "bitbucket_allowed_repos": ["ACME/pay"]}
CLOUD = {"bitbucket_deployment": "cloud", "bitbucket_url": "https://bitbucket.org", "bitbucket_token": TOKEN,
         "bitbucket_username": "bot@example.test", "bitbucket_allowed_repos": ["acme/pay"]}
GITHUB = {"github_token": TOKEN, "github_allowed_repositories": ["acme/pay"]}

pytestmark = pytest.mark.asyncio


def _context(config: dict) -> ToolContext:
    return ToolContext(user_id="", project_ids=["w1"], roles=[], session_id="", project_config=dict(config))


def _code(refusal) -> str | None:
    return refusal.code if refusal is not None else None


@pytest.mark.parametrize(("config", "repository", "code"), [
    (SERVER, "PAY", None),
    (SERVER, "other", "repository_not_allowed"),
    ({**SERVER, "bitbucket_url": " / "}, "pay", "connection_not_configured"),
    ({**SERVER, "bitbucket_allowed_repos": []}, "pay", "repository_not_allowed"),
    (CLOUD, "pay", None),
    ({**CLOUD, "bitbucket_url": ""}, "pay", None),  # a Cloud call itself refuses a connection without its URL
])
async def test_a_bitbucket_connection_names_why_it_may_not_read(config, repository, code):
    refusal = bitbucket_access_refusal(_context(config), project="acme", repository=repository)
    assert _code(refusal) == code
    assert refusal is None or TOKEN not in refusal.message


@pytest.mark.parametrize(("config", "repository", "code"), [
    (GITHUB, "pay", None),
    (GITHUB, "other", "repository_not_allowed"),
    ({**GITHUB, "github_token": ""}, "pay", "connection_not_configured"),
    ({"github_token": TOKEN}, "other", None),  # no allowlist: the token's own reach decides
])
async def test_a_github_connection_names_why_it_may_not_read(config, repository, code):
    assert _code(await github_access_refusal(_context(config), owner="acme", repository=repository)) == code


async def test_the_git_environment_is_only_for_the_connections_own_host():
    own = await git_fetch_environment(_context(SERVER), "https://bb.example.test/scm/ACME/pay.git")
    assert own is not None and any(TOKEN in value for value in own.values())
    assert await git_fetch_environment(_context(SERVER), "https://evil.example.test/scm/ACME/pay.git") is None
    keyless = _context({**SERVER, "bitbucket_token": ""})
    assert await git_fetch_environment(keyless, "https://bb.example.test/scm/ACME/pay.git") is None
    assert await required_git_environment(_context(SERVER), "https://bb.example.test/scm/ACME/pay.git") == own
    with pytest.raises(ValueError, match="host") as refused:
        await required_git_environment(_context(SERVER), "https://evil.example.test/scm/ACME/pay.git")
    assert TOKEN not in str(refused.value)


def _target(provider: str, deployment: str, config: dict) -> HostTarget:
    return HostTarget(provider, deployment, "Acme", "pay x", "7", "w1", "default", _context(config))


async def test_the_cloud_host_reads_the_pull_request_and_its_builds(monkeypatch):
    seen: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.raw_path.decode())
        if "/statuses" in request.url.path:
            return httpx.Response(200, json={"values": [{"state": "SUCCESSFUL"}, {"state": "INPROGRESS"}]})
        return httpx.Response(200, json={"state": "OPEN", "source": {"commit": {"hash": SHA}}})

    monkeypatch.setattr(_bitbucket_cloud, "_transport", lambda: httpx.MockTransport(answer))
    read = await BitbucketCloudHost().read(_target("bitbucket", "bitbucket_cloud", CLOUD))
    assert (read.pull_request.status, read.build_status, read.build_error) == ("open", "in_progress", None)
    assert seen == ["/2.0/repositories/acme/pay%20x/pullrequests/7",
                    f"/2.0/repositories/acme/pay%20x/commit/{SHA}/statuses?pagelen=100"]


async def test_a_cloud_refusal_reaches_the_caller_as_the_public_error(monkeypatch):
    refused = httpx.MockTransport(lambda _request: httpx.Response(403, json={"error": {"message": "no access"}}))
    monkeypatch.setattr(_bitbucket_cloud, "_transport", lambda: refused)
    with pytest.raises(CloudApiError) as error:
        await BitbucketCloudHost().read(_target("bitbucket", "bitbucket_cloud", CLOUD))
    assert (error.value.status, error.value.message) == (403, "no access")


@pytest.mark.parametrize(("combined", "build"), [
    ({"state": "success", "total_count": 2}, "successful"),
    ({"state": "pending", "total_count": 0}, None),  # GitHub's answer for a commit no check reported on
])
async def test_the_github_host_reads_the_pull_request_its_reviews_and_status(monkeypatch, combined, build):
    seen: list[tuple[str, dict | None]] = []

    async def answer(method, url, *, headers, params=None):
        assert method == "GET" and headers["Authorization"] == f"Bearer {TOKEN}"
        seen.append((url.removeprefix("https://api.github.com"), params))
        if url.endswith("/reviews"):
            return [{"user": {"login": "dave"}, "state": "APPROVED"}]
        return combined if url.endswith("/status") else {"state": "open", "head": {"sha": SHA}}

    monkeypatch.setattr(github_pull_request_reads, "_http_json", answer)
    read = await GitHubHost().read(_target("github", "github", GITHUB))
    assert (read.pull_request.status, read.build_status, read.build_error) == ("open", build, None)
    assert [item["username"] for item in read.pull_request.approvals] == ["dave"]
    repository = "/repos/Acme/pay%20x"
    assert seen == [(f"{repository}/pulls/7", None), (f"{repository}/pulls/7/reviews", {"per_page": 100}),
                    (f"{repository}/commits/{SHA}/status", None)]
