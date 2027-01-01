"""Impact signals name only recorded dependencies outside the change, and stay the same until the facts change."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import CodeGraphEdge, CodeGraphNode
from app.services.attention import impact_signals as module
from app.services.attention.impact_signals import impact_signals
from app.services.code_intelligence import storage_runtime
from app.services.code_intelligence.delivery_trace import get_delivery_trace
from tests.services.code_intelligence.contract_inputs_support import (
    CLIENT,
    SERVICE,
    add_profile,
    declaration,
    index_repository,
    published_snapshot,
)
from tests.services.code_intelligence.work_item_changes_support import (
    HEAD,
    OLD,
    OTHER_HEAD,
    _archive,
    _item,
    _row,
    _seed,
)
from tests.services.code_intelligence.workspace_graph_support import add_workspace

pytestmark = pytest.mark.asyncio

GUIDE = "# Guide\n\nSee [the endpoint](../api.py).\n"
HREF = "/chat?area=work&work_item_id=item-1"


def _commit(repo, revision, *files, commit=OLD):
    return {"repository": repo.id, "revision": revision, "commit": commit, "files": list(files)}


def _report(*commits, limits=()):
    return {"status": "direct_evidence", "work_item_id": "item-1", "commits": list(commits),
            "limits_reached": list(limits)}


def _by_kind(signals):
    assert len({row["kind"] for row in signals}) == len(signals)
    return {row["kind"]: row for row in signals}


async def _indexed(db, user, tmp_path):
    # Really indexed: ``web`` calls ``api`` through a declared contract, and a guide of ``api`` links to its code.
    workspace = await add_workspace(db)
    web = await index_repository(db, workspace, "web", tmp_path / "web", {"client.py": CLIENT})
    api = await index_repository(
        db, workspace, "api", tmp_path / "api",
        {"api.py": SERVICE, "other.py": "VALUE = 1\n", "docs/guide.md": GUIDE, "docs/unrelated.md": "# Other\n"})
    revisions = [(await published_snapshot(db, workspace, repo)).revision for repo in (web, api)]
    await add_profile(db, web, user, [declaration((web.id, revisions[0]), (api.id, revisions[1]))])
    return workspace, web, api, revisions


async def test_a_dependent_repository_and_a_linked_document_are_reported(db, auth_user, tmp_path):
    workspace, web, api, (_, revision) = await _indexed(db, auth_user, tmp_path)
    report = _report(_commit(api, revision, "api.py"))
    signals = await impact_signals(db, auth_user, workspace, [web.id, api.id], report)

    found = _by_kind(signals)
    assert set(found) == {"cross_repo_impact", "documentation_drift"}
    assert all(set(row) == {"kind", "subject", "reason", "evidence", "href", "version"} for row in signals)
    assert {row["href"] for row in signals} == {HREF}
    change = ["api: api.py", f"api@{OLD}"]
    assert found["cross_repo_impact"]["evidence"] == ["web: client.py", *change]
    assert found["cross_repo_impact"]["subject"] == "Change in api may affect web"
    assert found["documentation_drift"]["evidence"] == ["api: docs/guide.md", *change]

    # A repository the caller did not authorize is never named.
    alone = await impact_signals(db, auth_user, workspace, [api.id], report)
    assert [row["kind"] for row in alone] == ["documentation_drift"]


async def test_nothing_is_reported_without_a_recorded_dependency_outside_the_change(db, auth_user, tmp_path):
    workspace, web, api, (web_revision, revision) = await _indexed(db, auth_user, tmp_path)
    for commits in (
        [_commit(api, revision, "other.py")],
        [_commit(api, revision, "docs/guide.md")],
        [_commit(api, "older", "api.py")],
        [_commit(api, revision, "api.py", "docs/guide.md"), _commit(web, web_revision, "client.py", commit=HEAD)],
    ):
        assert await impact_signals(db, auth_user, workspace, [web.id, api.id], _report(*commits)) == []


async def test_an_incomplete_list_of_changed_files_never_claims_drift(db, auth_user, tmp_path):
    workspace, web, api, (_, revision) = await _indexed(db, auth_user, tmp_path)
    for limit in ("commit_limit", "file_limit", "history_limit"):
        report = _report(_commit(api, revision, "api.py"), limits=[limit])
        signals = await impact_signals(db, auth_user, workspace, [web.id, api.id], report)
        assert [row["kind"] for row in signals] == ["cross_repo_impact"]


async def test_a_real_delivery_trace_leads_to_a_signal(db, tmp_path, monkeypatch):
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    workspace, user = await _seed(db)
    item = await _item(db, workspace)
    app = await _archive(db, tmp_path, workspace, "app", HEAD, {"a.py": [_row(OLD, "APP-21")], "README.md": []})
    nodes = {row.path: row for row in await db.scalars(select(CodeGraphNode).where(CodeGraphNode.path.in_(
        ["a.py", "README.md"])))}
    source, target = nodes["README.md"], nodes["a.py"]
    db.add(CodeGraphEdge(run_id=source.run_id, graph_repository_id=source.graph_repository_id, edge_metadata={},
                         source_node_id=source.id, target_node_id=target.id, relation="references"))
    await db.flush()

    async def read(key):
        report = await get_delivery_trace(db, user, workspace_id=workspace, repository_ids=[app.id], work_item_key=key)
        return await impact_signals(db, user, workspace, [app.id], report)

    signal, = await read("APP-21")
    assert (signal["kind"], signal["href"]) == ("documentation_drift", f"/chat?area=work&work_item_id={item.id}")
    assert signal["evidence"] == ["app: README.md", "app: a.py", f"app@{OLD}"]
    assert await read("APP-22") == []


def _fake_impact(monkeypatch, affected, calls=None):
    async def impact(_db, *, workspace_id, repository_ids, files, depth, include_insights):
        assert not include_insights
        if calls is not None:
            calls.append(files)
        return {
            "repositories": [{"id": key, "name": f"name-{key}"} for key in repository_ids],
            "analyzed_files": [{"repository": repo, "path": path} for repo, _, path in files],
            "affected_files": [{"repository": repo, "path": path} for repo, path in affected],
        }

    monkeypatch.setattr(module, "get_workspace_change_impact", impact)


def _plain(revision="r1", commit=OLD, files=("a.py",)):
    return _report({"repository": "one", "revision": revision, "commit": commit, "files": list(files)})


async def test_the_version_changes_with_the_facts_and_not_with_the_index(monkeypatch):
    async def version(report, affected=(("two", "x.py"),)):
        _fake_impact(monkeypatch, affected)
        signal, = await impact_signals(None, None, "w", ["one", "two"], report)
        return signal["version"]

    first = await version(_plain())
    assert first == await version(_plain(revision="r2"))
    many = [("two", f"{index:02}.py") for index in range(30)]
    versions = {first, await version(_plain(commit=OTHER_HEAD)), await version(_plain(files=("a.py", "b.py"))),
                await version(_plain(), many), await version(_plain(), many[:-1])}
    # The last two differ only in a file beyond the evidence limit.
    assert len(versions) == 5


async def test_signals_evidence_and_input_are_bounded(monkeypatch):
    calls = []
    repositories = ["one", *(f"r{index:02}" for index in range(15))]
    _fake_impact(monkeypatch, [(key, f"{index}.py") for key in repositories[1:] for index in range(30)], calls)
    report = _plain(files=[f"src/{index}.py" for index in range(400)])
    signals = await impact_signals(None, None, "w", repositories, report)
    assert len(signals) == module.MAX_SIGNALS_PER_KIND
    assert len(calls) == 1 and len(calls[0]) == module.MAX_CHANGED_FILES
    limit = module.MAX_AFFECTED_EVIDENCE + 2 * module.MAX_CHANGE_EVIDENCE
    assert all(len(row["evidence"]) <= limit for row in signals)
    assert "30 files" in signals[0]["reason"]


async def test_a_report_without_direct_evidence_reads_no_graph(monkeypatch):
    calls = []
    _fake_impact(monkeypatch, [("two", "x.py")], calls)
    for report in ({**_plain(), "status": "evidence_unavailable"}, {**_plain(), "work_item_id": None},
                   _report(), _report({**_plain()["commits"][0], "repository": "foreign"})):
        assert await impact_signals(None, None, "w", ["one", "two"], report) == []
    assert calls == []
