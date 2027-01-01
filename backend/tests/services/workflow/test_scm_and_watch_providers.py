"""Source-control steps and watch events come from the installed provider packages; an absent one is refused clearly."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.connector_packs.github import workflow_scm as github_scm
from app.services.workflow_runs import watch, watch_events
from app.services.workflow_runs.platform import availability, repo_ref, scm, scm_comment, scm_provider
from app.services.workflow_runs.platform.dispatch import CLASS_NOT_CONFIGURED, FAILED, SUCCEEDED, ToolOutcome
from app.services.workflow_runs.watch_events import WatchEvent
from app.services.workflow_runs.watch_matching import matches
from app.services.workflow_runs.watch_provider import ci_access_reasons, watch_providers

UNREADABLE = "github_actions_unreadable"


@pytest.fixture
def no_providers(monkeypatch):
    monkeypatch.setattr(availability, "providers", dict)


def _run(provider: str = "github", **values):
    return SimpleNamespace(**{"repository": f"{provider}:acme/pay", "branch": "feature/x", "context": {},
                              "node_state": {}, "pull_request": None, **values})


def _ci(provider: str, condition: str, **values) -> bool:
    event = WatchEvent(condition, provider, "acme/pay", branch="feature/x", sha="abc", **values)
    return matches(event, {"repository": f"{provider}:acme/pay", "branch": "feature/x", "head_sha": "abc"})


async def _refuse(*_args, **_kwargs):
    raise AssertionError("an absent provider was reached")


def test_each_package_names_the_tools_of_every_step():
    assert set(repo_ref.TOOLS) == {"github", "gitlab", "bitbucket"}
    assert all(set(tools) == set(scm_provider.STEPS) for tools in repo_ref.TOOLS.values())
    assert set(watch_providers()) == {"github", "gitlab", "bitbucket", "jenkins"}
    readers = [provider.scm for provider in watch_providers().values() if provider.scm]
    assert len({reader.position for reader in readers}) == len(readers)


def test_the_tools_of_an_unknown_provider_are_no_real_tool():
    assert "other" not in repo_ref.TOOLS
    assert set(repo_ref.TOOLS["other"].values()) == {scm_provider.NOT_INSTALLED_TOOL}
    assert "other" not in repo_ref.TOOLS, "asking does not list it"


@pytest.mark.parametrize(("provider", "one_success_settles"), [("github", False), ("bitbucket", False),
                                                               ("gitlab", True)])
def test_each_provider_judges_what_one_ci_event_proves(provider, one_success_settles):
    assert _ci(provider, "ci.succeeded") is one_success_settles
    assert _ci(provider, "ci.failed")


def test_only_a_provider_that_reports_approvals_yields_the_approved_condition():
    approved = {"state": "OPEN", "reviewers": [{"approved": True}]}
    assert watch.pr_condition("bitbucket", approved) == "pr.approved"
    assert watch.pr_condition("github", approved) is None
    assert watch.pr_condition("other", {"state": "merged"}) == "pr.merged"


def test_only_the_reading_provider_shows_and_clears_its_access_reason():
    run = _run(node_state={"waiting": {"kind": "watching"}})
    watch._show_ci_access(run, "gitlab", True)
    assert "reason" not in run.node_state["waiting"]
    watch._show_ci_access(run, "github", True)
    assert run.node_state["waiting"]["reason"] == UNREADABLE and UNREADABLE in ci_access_reasons()
    watch._show_ci_access(run, "github", False)
    assert run.node_state["waiting"] == {"kind": "watching"}


@pytest.mark.asyncio
@pytest.mark.parametrize(("reason", "pulls", "found"), [
    ("A pull request already exists", [{"number": 4, "head_ref": "feature/x", "html_url": "u"}], 4),
    ("A pull request already exists", [{"number": 4, "head_ref": "other"}], None),
    ("A pull request already exists", [{"number": 4}, {"number": 5}], None),
    ("Validation failed", None, None),
])
async def test_an_interrupted_attempts_pull_request_is_found_again(reason, pulls, found):
    calls = []

    async def dispatch(_db, _run, tool, arguments, *, capability_class):
        calls.append((tool, arguments["head"], capability_class))
        return ToolOutcome(SUCCEEDED, {"pull_requests": pulls})

    ref = repo_ref.RepoRef("github", "acme/pay")
    result = await github_scm.opened_before(dispatch, None, _run(), ref, ToolOutcome(FAILED, {}, reason))
    assert (result or {}).get("number") == found
    assert calls == ([] if pulls is None else [("list_github_pull_requests", "acme:feature/x", "read_only")])


@pytest.mark.asyncio
async def test_without_its_provider_every_source_control_step_refuses_before_a_call(no_providers, monkeypatch):
    monkeypatch.setattr(scm, "dispatch_tool", _refuse)
    monkeypatch.setattr(scm_comment, "dispatch_tool", _refuse)
    run = _run(context={"local_path": "/nonexistent/copy"})
    for step in (scm.create_branch, scm.checkout, scm.push, scm.open_pr, scm_comment.comment):
        outcome = await step(None, run, {})
        assert (outcome.state, outcome.failure_class) == (FAILED, CLASS_NOT_CONFIGURED)
        assert outcome.reason == "the run's repository provider is not installed"
    unnamed = await scm.checkout(None, _run(repository=""), {})
    assert not any(word in unnamed.reason for word in ("github", "gitlab", "bitbucket"))


def test_without_its_provider_no_event_is_read_or_settles_a_commit(no_providers):
    merged = {"action": "closed", "repository": {"full_name": "acme/pay"},
              "pull_request": {"number": 4, "merged": True}}
    assert watch_events.scm_event(merged, {"X-GitHub-Event": "pull_request"}) is None
    assert watch_events.ci_event({"name": "deploy", "build": {"phase": "COMPLETED", "status": "SUCCESS"}}, {}) is None
    assert not _ci("gitlab", "ci.succeeded") and not _ci("github", "ci.failed")
    assert ci_access_reasons() == frozenset()
