"""A local denial of a Bitbucket write names a fixed code, which proves that nothing was sent."""

from __future__ import annotations

import pytest

from app.services.workflow_runs.platform.dispatch import read_outcome
from app.services.workflow_runs.platform.write_evidence import never_sent
from app.tools.bitbucket_impl import _bitbucket_internal_network as network
from app.tools.bitbucket_impl._bitbucket_branches import CreateBitbucketBranch
from app.tools.bitbucket_impl._bitbucket_delivery import AddBitbucketPullRequestComment
from app.tools.bitbucket_impl._bitbucket_pr_review import PostBitbucketPullRequestReview
from app.tools.bitbucket_impl._bitbucket_pull_requests import CreateBitbucketPullRequest, UpdateBitbucketPullRequest
from app.tools.results import annotate_tool_result_payload
from tests.tools.bitbucket_impl.bitbucket_repository_access_gate_support import _context, _workspace

WRITES = [
    (CreateBitbucketBranch, {"branch_name": "feature/x"}),
    (CreateBitbucketPullRequest, {"title": "t", "from_branch": "feature/x"}),
    (UpdateBitbucketPullRequest, {"pr_id": "5", "title": "t2"}),
    (AddBitbucketPullRequestComment, {"pr_id": "5", "text": "hello"}),
    (PostBitbucketPullRequestReview, {"pr_id": "5", "commit": "a" * 40, "summary": "s"}),
]


@pytest.fixture(autouse=True)
def no_request(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("a denied write reaches no transport")

    monkeypatch.setattr(network, "egress_transport", refuse)


def _denied(tool, result, code):
    assert (result["code"], result["connector"], result["repo_slug"]) == (code, "bitbucket", result["repo_slug"])
    assert never_sent(read_outcome(annotate_tool_result_payload(tool.name, result)))


@pytest.mark.parametrize(("tool", "params"), WRITES)
async def test_a_repository_outside_the_allowlist_is_a_proven_denial(db, tool, params):
    context = _context(db, await _workspace(db))
    result = await tool().execute({"project_key": "PROJ", "repo_slug": "other", **params}, context)
    assert result["error"] == "Repository PROJ/other is not allowed for this project"
    _denied(tool, result, "repository_not_allowed")


@pytest.mark.parametrize(("tool", "params"), WRITES)
async def test_a_denial_of_the_repository_policy_is_proven(tool, params):
    result = await tool().execute({"project_key": "PROJ", "repo_slug": "app", **params}, _context(None, "w"))
    assert "is denied by project repository policy" in result["error"]
    _denied(tool, result, "repository_operation_denied")
