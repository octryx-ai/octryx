"""A missing collection is not a successful, empty CI query."""

from unittest.mock import AsyncMock

import pytest

from app.tools.bitbucket_impl import _bitbucket_delivery as delivery
from app.tools.connectors import github, gitlab


@pytest.mark.parametrize("cloud", [False, True])
async def test_bitbucket_rejects_missing_status_list(monkeypatch, cloud):
    monkeypatch.setattr(delivery, "_repository", lambda *_: ("org", "repo", None))
    monkeypatch.setattr(delivery, "cloud_context", lambda _: cloud)
    reply = AsyncMock(return_value={})
    monkeypatch.setattr(delivery.cloud_ops, "cloud_request", reply)
    monkeypatch.setattr(delivery._bitbucket_internal_network, "_bitbucket_json_get", reply)
    tool = delivery.GetBitbucketBuildStatuses()
    assert "error" in await tool.execute({"commit": "a" * 40}, None)
    reply.return_value = {"values": []}
    assert (await tool.execute({"commit": "a" * 40}, None))["statuses"] == []


async def test_github_rejects_missing_run_list(monkeypatch):
    monkeypatch.setattr(github, "_resolve_github_repo", lambda *_: ("org", "repo"))
    monkeypatch.setattr(github, "_limit", lambda *a, **kw: 10)
    monkeypatch.setattr(github, "_github_base_url", lambda _: "https://example.org")
    monkeypatch.setattr(github, "github_web_base", lambda _: "https://example.org")
    monkeypatch.setattr(github, "_github_headers", AsyncMock(return_value={}))
    reply = AsyncMock(return_value={})
    monkeypatch.setattr(github, "_http_json", reply)
    tool = github.ListGitHubActionRunsTool()
    assert "error" in await tool.execute({}, None)
    reply.return_value = {"workflow_runs": []}
    assert (await tool.execute({}, None))["workflow_runs"] == []


async def test_gitlab_rejects_an_empty_string_instead_of_a_list(monkeypatch):
    monkeypatch.setattr(gitlab, "_resolve_gitlab_project", lambda *_: "org/repo")
    monkeypatch.setattr(gitlab, "require_gitlab_repository_operation", AsyncMock(return_value=None))
    monkeypatch.setattr(gitlab, "_limit", lambda *a, **kw: 10)
    monkeypatch.setattr(gitlab, "_gitlab_base_url", lambda _: "https://example.org")
    monkeypatch.setattr(gitlab, "gitlab_web_base", lambda _: "https://example.org")
    monkeypatch.setattr(gitlab, "_gitlab_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(gitlab, "_http_json", AsyncMock(return_value=""))
    assert "error" in await gitlab.ListGitLabPipelinesTool().execute({}, None)
