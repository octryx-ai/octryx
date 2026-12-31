"""The comments of one pull request can be read in full, whether it is still open or not."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.tools.bitbucket_impl import _bitbucket_internal_network
from app.tools.bitbucket_impl import _bitbucket_pr_comments as comments
from app.tools.bitbucket_impl import _bitbucket_pr_review as review

pytestmark = pytest.mark.asyncio
PARAMS = {"project_key": "acme", "repo_slug": "payments", "comments_pr_id": "7"}


def _context(monkeypatch, deployment: str) -> SimpleNamespace:
    monkeypatch.setattr(review, "_repository", lambda params, _context: ("acme", "payments", None))
    return SimpleNamespace(project_config={"bitbucket_deployment": deployment})


async def test_cloud_reads_every_page_of_the_one_pull_request(monkeypatch):
    calls: list[tuple[str, int]] = []

    async def request(_context, _method, path, *, params=None):
        calls.append((path, params["page"]))
        page = params["page"]
        return {"values": [{"id": page, "content": {"raw": f"text {page}"}}], "next": "more" if page == 1 else None}

    monkeypatch.setattr(comments, "cloud_request", request)
    read = await review.ListBitbucketPullRequestHeads().execute(PARAMS, _context(monkeypatch, "cloud"))
    assert [item["body"] for item in read["comments"]] == ["text 1", "text 2"] and "pull_requests" not in read
    path = "/repositories/acme/payments/pullrequests/7/comments"
    assert calls == [(path, 1), (path, 2)]


async def test_server_reads_the_one_pull_request(monkeypatch):
    paths: list[str] = []

    async def get(_context, path, *, params=None):
        paths.append(path)
        return {"values": [{"action": "COMMENTED", "comment": {"id": 5, "text": "hello", "createdDate": 1000}}]}

    monkeypatch.setattr(_bitbucket_internal_network, "_bitbucket_json_get", get)
    read = await review.ListBitbucketPullRequestHeads().execute(PARAMS, _context(monkeypatch, "server"))
    assert [item["body"] for item in read["comments"]] == ["hello"]
    assert paths == ["/rest/api/1.0/projects/acme/repos/payments/pull-requests/7/activities"]


async def test_a_malformed_number_is_refused(monkeypatch):
    read = await review.ListBitbucketPullRequestHeads().execute(
        {**PARAMS, "comments_pr_id": "7/../8"}, _context(monkeypatch, "cloud"))
    assert "pull request number" in read["error"]
