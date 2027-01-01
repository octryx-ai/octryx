"""The host supplies the tool governance of the GitHub evidence; without it nothing is read, cached or not."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.models import BuiltInToolConfig
from app.runtime_lifecycle import (
    get_platform_runtime,
    replace_platform_runtime_for_tests,
)
from app.services.code_intelligence import github_evidence as module
from app.services.code_intelligence.github_issue_cache import IssueCache
from tests.knowledge_evidence_seed_support import seed_member
from tests.services.code_intelligence.github_issue_support import EVIDENCE, TARGET, install_github
from tests.services.code_intelligence.workspace_graph_support import add_repository, add_workspace

CHECKS = [
    ("visible", module.ISSUE_TOOL),
    ("checks", module.ISSUE_TOOL, {"repository": "acme/api", "issue_number": "7"}),
]


class _Governance:
    def __init__(self, *, hidden=None, refusal=None):
        self.hidden, self.refusal, self.calls = hidden, refusal, []

    def is_tool_visible(self, tool_name, _project_config):
        self.calls.append(("visible", tool_name))
        return self.hidden is None

    async def run_governed_tool_checks(self, tool_name, params, _context):
        self.calls.append(("checks", tool_name, params))
        return self.refusal


@pytest.fixture
def github(monkeypatch):
    monkeypatch.setattr(module, "_CACHE", IssueCache())
    return install_github(monkeypatch)


@pytest.fixture
def without_runtime():
    runtime = get_platform_runtime()
    yield lambda: replace_platform_runtime_for_tests(None)
    replace_platform_runtime_for_tests(runtime)


async def _seed(db):
    workspace = await add_workspace(db)
    member = SimpleNamespace(id=await seed_member(db, workspace_id=workspace, role="viewer"))
    db.add(BuiltInToolConfig(tool_name="github", project_id=workspace, is_active=True, config={
        "github_token": "fake-default", "github_allowed_repositories": ["acme/api"]}))
    await add_repository(db, workspace, "api", provider="github", remote_url="https://github.com/acme/api.git")
    return lambda: module.github_evidence(db, member, workspace, {TARGET})


def _install(monkeypatch, governance):
    runtime = get_platform_runtime()
    monkeypatch.setattr(runtime, "workflow_actions", replace(runtime.workflow_actions, governance=governance))
    return governance


async def test_the_host_governance_decides_every_request_also_a_cached_one(db, github, monkeypatch):
    ask = await _seed(db)
    governance = _install(monkeypatch, _Governance())
    for _ in range(2):
        assert await ask() == {TARGET: EVIDENCE}
    assert governance.calls == CHECKS * 2
    assert len(github.requests) == 1


@pytest.mark.parametrize(("refused", "asked"), [
    ({"hidden": {"error": "hidden"}}, CHECKS[:1]),
    ({"refusal": {"error": "denied"}}, CHECKS),
])
async def test_a_later_refusal_withholds_a_cached_issue(db, github, monkeypatch, refused, asked):
    ask = await _seed(db)
    assert await ask() == {TARGET: EVIDENCE}
    governance = _install(monkeypatch, _Governance(**refused))
    assert await ask() == {}
    assert governance.calls == asked
    assert len(github.requests) == 1


async def test_without_a_host_even_a_cached_issue_is_withheld(db, github, without_runtime):
    ask = await _seed(db)
    assert await ask() == {TARGET: EVIDENCE}
    without_runtime()
    answer = await ask()
    assert answer == {} and answer.incomplete
    assert len(github.requests) == 1


async def test_a_host_without_governance_reads_nothing(db, github, monkeypatch):
    ask = await _seed(db)
    _install(monkeypatch, None)
    answer = await ask()
    assert answer == {} and answer.incomplete
    assert github.requests == []


def test_visibility_uses_one_decision_without_creating_a_refusal(monkeypatch):
    from app.tools import registry_governance, visibility

    calls = []

    def decide(tool_name, config):
        calls.append((tool_name, config))
        return SimpleNamespace(visible=False)

    monkeypatch.setattr(visibility, "tool_visibility_decision", decide)
    assert registry_governance.is_tool_visible(module.ISSUE_TOOL, {}) is False
    assert calls == [(module.ISSUE_TOOL, {})]
