"""GitHub issues are read only for an authorized person, an approved repository and one connection that names it."""

from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest

from app.models import BuiltInToolConfig
from app.services.code_intelligence import github_evidence as module
from app.services.code_intelligence.github_issue_cache import IssueCache, Scope
from app.services.code_intelligence.github_issue_reader import IssueRead
from app.services.named_connections.routes_model import (
    NAMED_CONNECTIONS_KEY,
    NamedConnectionRoutes,
    ResolvedNamedConnection,
)
from app.tool_contracts.context import ToolContext
from tests.knowledge_evidence_seed_support import seed_member, seed_outsider
from tests.services.code_intelligence.github_issue_support import EVIDENCE, TARGET, install_github, issue_payload
from tests.services.code_intelligence.workspace_graph_support import add_repository, add_workspace

pytestmark = pytest.mark.asyncio

DEFAULT = {"github_token": "fake-default", "github_allowed_repositories": ["acme/api"]}


@pytest.fixture(autouse=True)
def _own_cache(monkeypatch):
    monkeypatch.setattr(module, "_CACHE", IssueCache())


@pytest.fixture
def github(monkeypatch):
    return install_github(monkeypatch)


@pytest.fixture
def tool_allowed(monkeypatch):
    async def allowed(_params, _context):
        return True

    monkeypatch.setattr(module, "_tool_allowed", allowed)


def _named(ref, *keys, token="fake-named", level="write", **config):
    return ResolvedNamedConnection(
        ref, "github", ref, "workspace", frozenset(keys), {"github_token": token, **config}, level=level)


async def _token(base, *named, recorded="", ambiguous=(), target=TARGET):
    config = dict(base)
    if named or ambiguous:
        config[NAMED_CONNECTIONS_KEY] = NamedConnectionRoutes(tuple(named), ambiguous=frozenset(ambiguous))
    granted = await module._grant(None, _context(config), target, recorded)
    return granted[1] if granted else ""


def _context(config, **fields):
    return ToolContext(user_id="u", project_ids=["w"], roles=[], session_id="", project_config=config, **fields)


def _authorize(monkeypatch, targets, connection="default"):
    reads = [IssueRead(target, Scope("u", "workspace", connection), "fake") for target in targets]

    async def authorized(_db, _user_id, _workspace, _wanted):
        return reads

    monkeypatch.setattr(module, "_authorized", authorized)


async def _seed(db, *, config=None, **repository):
    workspace = await add_workspace(db)
    member = await seed_member(db, workspace_id=workspace, role="viewer")
    db.add(BuiltInToolConfig(tool_name="github", project_id=workspace, is_active=True, config=config or dict(DEFAULT)))
    await add_repository(
        db, workspace, "api", **{"provider": "github", "remote_url": "https://github.com/acme/api.git", **repository})
    return workspace, SimpleNamespace(id=member)


async def test_a_member_reads_an_issue_of_an_approved_repository(db, github):
    workspace, member = await _seed(db)
    assert await module.github_evidence(db, member, workspace, {TARGET}) == {TARGET: EVIDENCE}
    [request] = github.requests
    assert request.method == "GET" and str(request.url) == "https://api.github.com/repos/acme/api/issues/7"
    assert request.headers["Authorization"] == "Bearer fake-default"


async def test_a_person_outside_the_workspace_reads_nothing(db, github):
    workspace, _member = await _seed(db)
    outsider = SimpleNamespace(id=await seed_outsider(db))
    assert await module.github_evidence(db, outsider, workspace, {TARGET}) == {}
    assert github.requests == []


def _refused_checks(monkeypatch, refusal, *, required=False):
    from app.services.tool_approval import rules
    from app.tools import registry_governance

    calls = []

    async def checks(_tool, params, _context):
        calls.append(params)
        return refusal

    monkeypatch.setattr(rules, "tool_approval_requirement", lambda *_a, **_k: SimpleNamespace(required=required))
    monkeypatch.setattr(registry_governance, "run_governed_tool_checks", checks)
    return calls


async def test_a_denied_or_approval_bound_tool_is_not_worked_around(monkeypatch):
    calls = _refused_checks(monkeypatch, {"error": "denied"}, required=True)
    assert await module._tool_allowed({}, _context({})) is False
    assert calls == []  # They would open an approval request.
    _refused_checks(monkeypatch, {"error": "denied"})
    with pytest.raises(module._ToolRefusedError):
        await module._tool_allowed({}, _context({}))


@pytest.mark.parametrize("refusal", [
    {"reason": "cedar_policy_denied"}, {"tool_execution": {"reason": "cedar_policy_denied"}},
])
async def test_a_refusal_that_may_depend_on_the_target_covers_only_that_target(monkeypatch, refusal):
    _refused_checks(monkeypatch, refusal)
    assert await module._tool_allowed({}, _context({})) is False


async def test_a_refusal_for_every_target_is_met_once(db, github, monkeypatch):
    workspace, member = await _seed(db)
    calls = _refused_checks(monkeypatch, {"error": "denied"})
    targets = {("acme", "api", number) for number in (7, 8, 9)}
    found = await module.github_evidence(db, member, workspace, targets)
    assert found == {} and not found.incomplete
    assert len(calls) == 1 and github.requests == []


async def test_a_blocked_tool_leaves_no_denial_in_the_persons_name(db, github, monkeypatch):
    from app.services.decisions import tool_dispatch

    recorded = []
    monkeypatch.setattr(tool_dispatch, "record_gate_decision", lambda **fields: recorded.append(fields))
    workspace, member = await _seed(db)
    original = module._tool_context

    async def blocked(*args):
        context = await original(*args)
        policy = {"tool_policy": {"denylist": [module.ISSUE_TOOL]}}
        return replace(context, project_config={**context.project_config, **policy})

    monkeypatch.setattr(module, "_tool_context", blocked)
    assert await module.github_evidence(db, member, workspace, {TARGET}) == {}
    assert recorded == [] and github.requests == []


async def test_the_quiet_check_applies_the_role_the_connector_and_the_policy():
    assert module._tool_offered(_context(DEFAULT))
    assert not module._tool_offered(_context({}))
    assert not module._tool_offered(_context({**DEFAULT, "github_enabled": False}))
    assert not module._tool_offered(_context({**DEFAULT, "tool_policy": {"denylist": [module.ISSUE_TOOL]}}))
    assert not module._tool_offered(_context(DEFAULT, work_role_grant="unreadable"))


async def test_a_target_without_a_connection_never_reaches_the_tool_checks(monkeypatch):
    calls = _refused_checks(monkeypatch, {"error": "denied"})
    assert await _token(DEFAULT, target=("acme", "web", 7)) == ""
    assert calls == []


@pytest.mark.parametrize("repository", [
    {"config_json": {"operation_policy": {"read": False}}},
    {"is_active": False},
    {"provider": "gitlab"},
    {"remote_url": "https://github.com/other/api.git"},  # The same name of another owner.
    {"remote_url": "https://ghe.example.test/acme/api.git"},
    {"remote_url": "https://user:secret@github.com/acme/api.git"},
])
async def test_only_a_readable_repository_with_exactly_this_remote_is_approved(db, github, repository):
    workspace, member = await _seed(db, **repository)
    assert await module.github_evidence(db, member, workspace, {TARGET}) == {}
    assert github.requests == []


async def test_records_that_disagree_approve_nothing(db):
    workspace, _member = await _seed(db, config_json={"connection_id": "one"})
    assert await module._approved_repositories(db, workspace) == {"acme/api": "one"}
    remote = {"provider": "github", "remote_url": "git@github.com:Acme/API.git"}
    second = await add_repository(db, workspace, "copy", **remote, config_json={})
    assert await module._approved_repositories(db, workspace) == {"acme/api": "one"}
    second.config_json = {"connection_id": "two"}
    await db.flush()
    assert await module._approved_repositories(db, workspace) == {}


async def test_the_one_connection_that_names_the_repository_serves_it(tool_allowed):
    assert await _token(DEFAULT) == "fake-default"
    assert await _token({}, _named("owner", "acme")) == "fake-named"
    assert await _token({}, _named("repo", "acme/api")) == "fake-named"
    assert await _token(DEFAULT, _named("repo", "acme/api"), recorded="repo") == "fake-named"
    assert await _token(DEFAULT, _named("read", "acme/api", level="read")) == "fake-named"


async def test_no_unscoped_ambiguous_or_foreign_connection_is_used(tool_allowed):
    assert await _token({"github_token": "fake-default"}) == ""  # Unrestricted, so nobody approved this repository.
    assert await _token({**DEFAULT, "github_allowed_repositories": ["acme/web"]}) == ""
    assert await _token({"github_allowed_repositories": ["acme/api"]}) == ""  # Never an anonymous call.
    assert await _token({}, _named("web", "acme/web")) == ""
    assert await _token(DEFAULT, _named("web", "acme/web"), recorded="web") == ""
    assert await _token(DEFAULT, recorded="gone") == ""
    assert await _token({}, ambiguous=[("github", "acme/api")]) == ""
    assert await _token({}, _named("off", "acme/api", level="off")) == ""
    assert await _token({}, _named("empty", "acme/api", token="")) == ""
    assert await _token({}, _named("ghe", "acme/api", github_url="https://ghe.example.test/api/v3")) == ""


async def test_a_refused_tool_yields_no_token(monkeypatch):
    async def refused(_params, _context):
        return False

    monkeypatch.setattr(module, "_tool_allowed", refused)
    assert await _token(DEFAULT) == ""


async def test_a_second_call_is_answered_from_the_cache_after_a_fresh_permission_check(db, github, monkeypatch):
    workspace, member = await _seed(db)
    first = await module.github_evidence(db, member, workspace, {TARGET})
    first[TARGET]["title"] = "changed by the caller"
    assert await module.github_evidence(db, member, workspace, {TARGET}) == {TARGET: EVIDENCE}
    assert len(github.requests) == 1
    monkeypatch.setattr(module, "_tool_offered", lambda _context: False)
    assert await module.github_evidence(db, member, workspace, {TARGET}) == {}


async def test_an_answer_is_not_shared_with_another_member(db, github):
    workspace, member = await _seed(db)
    other = SimpleNamespace(id=await seed_member(db, workspace_id=workspace, role="viewer"))
    for person in (member, other):
        assert await module.github_evidence(db, person, workspace, {TARGET}) == {TARGET: EVIDENCE}
    assert len(github.requests) == 2


async def test_the_limit_counts_only_authorized_issues_that_github_must_answer(github, monkeypatch):
    targets = [("acme", "api", number) for number in range(1, module.MAX_ISSUES + 3)]
    _authorize(monkeypatch, targets)
    user = SimpleNamespace(id="u")
    first = await module.github_evidence(None, user, "workspace", set(targets))
    assert list(first) == targets[:module.MAX_ISSUES] and first.incomplete
    second = await module.github_evidence(None, user, "workspace", set(targets))
    assert set(second) == set(targets) and not second.incomplete
    assert len(github.requests) == len(targets)


async def test_a_pull_request_is_asked_for_once_and_hides_nothing(github, monkeypatch):
    github.answer = lambda _request: httpx.Response(200, json=issue_payload(pull_request={}))
    _authorize(monkeypatch, [TARGET])
    for _ in range(2):
        found = await module.github_evidence(None, SimpleNamespace(id="u"), "workspace", {TARGET})
        assert found == {} and not found.incomplete
    assert len(github.requests) == 1


@pytest.mark.parametrize("response", [
    httpx.Response(401), httpx.Response(403, headers={"retry-after": "60"}), httpx.Response(503),
])
async def test_the_next_call_does_not_ask_a_connection_that_is_paused(github, monkeypatch, response):
    github.answer = lambda _request: response
    _authorize(monkeypatch, [TARGET])
    for _ in range(2):
        found = await module.github_evidence(None, SimpleNamespace(id="u"), "workspace", {TARGET})
        assert found == {} and found.incomplete
    assert len(github.requests) == 1


async def test_invalid_targets_are_dropped_and_every_valid_one_is_authorized(monkeypatch):
    asked = []

    async def authorized(_db, _user_id, _workspace, wanted):
        asked.append(wanted)
        return []

    monkeypatch.setattr(module, "_authorized", authorized)
    user = SimpleNamespace(id="u")
    invalid = {("acme", "..", 7), ("acme/x", "api", 7), ("acme", "api?x", 7), ("acme\n", "api", 7), ("acme", "api", 0),
               ("acme", "api", True), ("acme", "api", "7")}
    assert await module.github_evidence(None, user, "workspace", invalid) == {}
    assert await module.github_evidence(None, user, "", {TARGET}) == {}
    assert asked == []
    many = {("acme", "api", number) for number in range(1, module.MAX_ISSUES + 5)}
    await module.github_evidence(None, user, "workspace", many)
    assert asked == [sorted(many)]
