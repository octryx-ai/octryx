"""Which way self-approval and output marking depend on their owners, and what happens when a lookup fails."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import ai_marking, ai_marking_responsible
from app.services.approval_resolution import resolution_service, self_approval
from app.services.governance import four_eyes
from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

LIFECYCLES = ("instructions", "model_policy", "policy_engine", "prompt_catalog", "skill_catalog")


@pytest.fixture(scope="module")
def package_graph() -> dict[str, set[str]]:
    index = index_sources(app_sources())
    graph: dict[str, set[str]] = {}
    for module in index.app_modules:
        targets = {package_of(edge) for edge in import_edges(index, module, module_level_only=False)}
        graph.setdefault(package_of(module), set()).update(targets - {package_of(module)})
    return graph


def test_the_separated_packages_are_in_no_import_cycle(package_graph):
    names = {f"app.services.{package}" for package in (
        "governance", "ai_marking", "ai_marking_responsible", "repository_identity", "review_bot_contracts")}
    assert names <= set(package_graph)
    assert [names & set(found) for found in cycles(package_graph) if names & set(found)] == []


def test_the_rules_and_lifecycles_never_import_the_approval_execution(package_graph):
    importers = {name for name in ("governance", *LIFECYCLES)
                 if "app.services.approval" in package_graph[f"app.services.{name}"]}
    assert importers == set()
    assert "app.services.pr_review_bot" not in package_graph["app.services.ai_marking_responsible"]


@pytest.mark.asyncio
async def test_a_refused_self_approval_decides_nothing(monkeypatch):
    calls: list[dict] = []
    source: str | None = None

    async def decide(_db, **fields):
        calls.append(fields)

    async def current_source(_db):
        return source

    monkeypatch.setattr(resolution_service, "decide_pending_approval", decide)
    monkeypatch.setattr(four_eyes, "self_approval_source", current_source)
    approval = SimpleNamespace(id="approval-1", requested_by="admin-1")

    async def refusal(actor_id: str) -> str:
        with pytest.raises(four_eyes.SelfApprovalRefusedError) as refused:
            await self_approval.self_approve_pending(None, approval, actor_id=actor_id)
        return refused.value.code

    assert await refusal("admin-1") == four_eyes.REFUSAL_SELF_APPROVAL_NOT_ALLOWED
    source = four_eyes.SELF_APPROVAL_SOURCE_RULE
    assert await refusal("admin-2") == four_eyes.REFUSAL_SELF_APPROVAL_NOT_ALLOWED
    assert calls == []
    assert await refusal("admin-1") == four_eyes.REFUSAL_NOT_PENDING
    assert calls == [{"approval_id": "approval-1", "resolved_by": "admin-1", "status": "approved",
                      "reason": four_eyes.SELF_APPROVAL_REASON}]


@pytest.mark.asyncio
async def test_a_failed_responsible_lookup_leaves_the_text_unmarked(monkeypatch):
    async def broken(*_args, **_kwargs):
        raise LookupError("no answer")

    monkeypatch.setattr(ai_marking_responsible, "responsible_name", broken)
    assert await ai_marking.run_marking_facts(object(), SimpleNamespace()) is None
    assert await ai_marking.marking_facts(SimpleNamespace(db=object(), session_id=None)) is None
