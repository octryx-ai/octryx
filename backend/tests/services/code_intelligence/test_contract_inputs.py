"""Contract evidence comes from verified indexed source, or not at all."""

from __future__ import annotations

import pytest
from octryx_code_intelligence import Snapshot
from octryx_code_intelligence.contracts import resolve_contracts
from sqlalchemy import select

from app.config import get_settings
from app.models import CodeGraphChunk, CodeGraphNode
from app.services.code_intelligence import contract_inputs, contract_sources
from app.services.code_intelligence.contract_inputs import enrich_snapshot, load_declarations
from tests.services.code_intelligence.contract_inputs_support import (
    CLIENT,
    SERVICE,
    add_profile,
    declaration,
    evidence,
    index_repository,
    published_snapshot,
)
from tests.services.code_intelligence.workspace_graph_support import add_workspace

pytestmark = pytest.mark.asyncio

UNAVAILABLE = "contract source unavailable: client.py"
CALL = 'def load(key):\n    return requests.get(f"https://service.example/items/{key}")\n'
# The constants lie after the stored file chunk and outside every symbol chunk.
LARGE_CLIENT = "import requests\n" + "".join(f"VALUE_{index} = {index}\n" for index in range(250)) + CALL


async def _client(db, root, text=CLIENT, **fields):
    workspace = await add_workspace(db)
    repo = await index_repository(db, workspace, "web", root, {"client.py": text}, **fields)
    snapshot = await published_snapshot(db, workspace, repo)
    row = declaration((repo.id, snapshot.revision), ("other", "a" * 40))
    arguments = {"workspace_id": workspace, "repository_id": repo.id, "snapshot": snapshot, "declarations": [row]}
    return repo, arguments


async def _managed_client(db, tmp_path, monkeypatch, text=LARGE_CLIENT):
    # Index a repository whose root is the mirror path the platform settings give it.
    from app.services.code_intelligence.indexing import run_code_index
    from app.services.code_intelligence.mirror import mirror_path

    monkeypatch.setattr(get_settings(), "code_mirror_root", str(tmp_path / "mirrors"))
    repo, arguments = await _client(db, tmp_path / "first", text)
    root = mirror_path(repo)
    root.mkdir(parents=True)
    (root / "client.py").write_text(text, encoding="utf-8")
    repo.repo_root = str(root)
    await db.flush()
    await run_code_index(db, repository_id=repo.id, force=True, trigger="test")
    snapshot = await published_snapshot(db, repo.project_id, repo)
    row = {**arguments["declarations"][0], "consumer_revision": snapshot.revision}
    return root, {**arguments, "snapshot": snapshot, "declarations": [row]}


async def test_a_stored_declaration_becomes_a_link_from_indexed_source(db, auth_user, tmp_path):
    workspace = await add_workspace(db)
    web = await index_repository(db, workspace, "web", tmp_path / "web", {"client.py": CLIENT})
    api = await index_repository(db, workspace, "api", tmp_path / "api", {"api.py": SERVICE})
    plain = [await published_snapshot(db, workspace, repo) for repo in (web, api)]
    row = declaration((web.id, plain[0].revision), (api.id, plain[1].revision))
    await add_profile(db, web, auth_user, [row])

    declarations = await load_declarations(db, workspace_id=workspace, repository_ids=[web.id, api.id])
    links, warnings = resolve_contracts(plain, declarations)
    assert (links, [item["code"] for item in warnings]) == ([], ["evidence_missing"])
    enriched = [
        await enrich_snapshot(
            db, workspace_id=workspace, repository_id=item.repository, snapshot=item, declarations=declarations
        )
        for item in plain
    ]
    links, warnings = resolve_contracts(enriched, declarations)

    assert warnings == []
    assert [(link.source.repository, link.target.repository, link.line) for link in links] == [(web.id, api.id, 5)]
    for before, after in zip(plain, enriched, strict=True):
        assert after.revision == before.revision
        assert [node["id"] for node in after.as_dict()["nodes"]] == [node["id"] for node in before.as_dict()["nodes"]]
        assert after.as_dict()["edges"] == before.as_dict()["edges"]
    assert evidence(plain[0]) == {}


async def test_a_false_declaration_stays_unverified(db, tmp_path):
    _, arguments = await _client(db, tmp_path)
    row = {**arguments["declarations"][0], "method": "POST", "route": "/other", "consumer_line": 1}
    result = await enrich_snapshot(db, **{**arguments, "declarations": [row]})
    assert evidence(result) == {
        "load": [{"side": "consumer", "method": "GET", "route": "/items/{}", "line": 5, "complete": True}]
    }


async def test_changed_stored_text_gives_no_evidence_and_no_disk_read(db, tmp_path):
    repo, arguments = await _client(db, tmp_path)
    for chunk in await db.scalars(select(CodeGraphChunk).where(CodeGraphChunk.code_repository_id == repo.id)):
        chunk.content = chunk.content.replace("requests.get", "requests.put")
    await db.flush()
    # The unchanged file is still in the repository root, which the platform does not manage.
    assert (tmp_path / "client.py").read_text(encoding="utf-8") == CLIENT
    result = await enrich_snapshot(db, **arguments)
    assert evidence(result) == {}
    assert UNAVAILABLE in result.as_dict()["warnings"]


async def test_unauthorized_or_other_revisions_are_returned_unchanged(db, tmp_path):
    repo, arguments = await _client(db, tmp_path)
    snapshot, row = arguments["snapshot"], arguments["declarations"][0]
    data = snapshot.as_dict()
    moved = Snapshot(repo.id, "b" * 40, data["nodes"], data["edges"])
    denied = [
        {"workspace_id": await add_workspace(db)},
        {"repository_id": "other"},
        {"snapshot": moved, "declarations": [{**row, "consumer_revision": "b" * 40}]},
        {"declarations": [{**row, "consumer_revision": "b" * 40}]},
        {"declarations": [{**row, "consumer_path": "../client.py"}]},
        {"declarations": [{**row, "http_contracts": []}, "text", None]},
        {"declarations": []},
    ]
    for changes in denied:
        request = {**arguments, **changes}
        assert await enrich_snapshot(db, **request) is request["snapshot"]
    repo.config_json = {"operation_policy": {"read": False}}
    await db.flush()
    assert await enrich_snapshot(db, **arguments) is snapshot


async def test_a_cut_snapshot_gets_no_evidence(db, tmp_path):
    _, arguments = await _client(db, tmp_path)
    data = arguments["snapshot"].as_dict()
    kept = [node for node in data["nodes"] if node["name"] != "load"]
    assert len(kept) == len(data["nodes"]) - 1
    cut = Snapshot(data["repository"], data["revision"], kept, [])
    result = await enrich_snapshot(db, **{**arguments, "snapshot": cut})
    assert evidence(result) == {}
    assert UNAVAILABLE in result.as_dict()["warnings"]


async def test_evidence_of_the_index_run_is_kept(db, tmp_path):
    repo, arguments = await _client(db, tmp_path)
    stored = [{"side": "consumer", "method": "GET", "route": "/indexed", "line": 5, "complete": True}]
    node = await db.scalar(
        select(CodeGraphNode).where(CodeGraphNode.path == "client.py", CodeGraphNode.name == "load")
    )
    node.node_metadata = {**node.node_metadata, "http_contracts": stored}
    await db.flush()
    snapshot = await published_snapshot(db, repo.project_id, repo)
    result = await enrich_snapshot(db, **{**arguments, "snapshot": snapshot})
    assert result is snapshot and evidence(result) == {"load": stored}


async def test_blank_lines_between_stored_chunks_are_reconstructed(db, tmp_path):
    _, arguments = await _client(db, tmp_path, "import requests\n" + "\n" * 250 + CALL)
    result = await enrich_snapshot(db, **arguments)
    assert [row["line"] for row in evidence(result)["load"]] == [253]


async def test_an_incomplete_file_of_an_unmanaged_root_is_unavailable(db, tmp_path):
    _, arguments = await _client(db, tmp_path, LARGE_CLIENT)
    result = await enrich_snapshot(db, **arguments)
    assert evidence(result) == {} and UNAVAILABLE in result.as_dict()["warnings"]


async def test_a_managed_checkout_completes_the_stored_text(db, tmp_path, monkeypatch):
    root, arguments = await _managed_client(db, tmp_path, monkeypatch)
    result = await enrich_snapshot(db, **arguments)
    assert [row["line"] for row in evidence(result)["load"]] == [253]

    (root / "client.py").write_text(LARGE_CLIENT + "\n# later commit\n", encoding="utf-8")
    moved = await enrich_snapshot(db, **arguments)
    assert evidence(moved) == {} and UNAVAILABLE in moved.as_dict()["warnings"]


async def test_a_link_in_a_managed_checkout_is_not_followed(db, tmp_path, monkeypatch):
    root, arguments = await _managed_client(db, tmp_path, monkeypatch)
    outside = tmp_path / "outside.py"
    outside.write_text(LARGE_CLIENT, encoding="utf-8")
    (root / "client.py").unlink()
    (root / "client.py").symlink_to(outside)
    result = await enrich_snapshot(db, **arguments)
    assert evidence(result) == {} and UNAVAILABLE in result.as_dict()["warnings"]


async def test_limits_are_reported(db, tmp_path, monkeypatch):
    _, arguments = await _client(db, tmp_path)
    monkeypatch.setattr(contract_sources, "MAX_TOTAL_BYTES", 10)
    over_budget = await enrich_snapshot(db, **arguments)
    assert evidence(over_budget) == {} and UNAVAILABLE in over_budget.as_dict()["warnings"]
    monkeypatch.setattr(contract_inputs, "MAX_SOURCE_PATHS", 0)
    no_paths = await enrich_snapshot(db, **arguments)
    assert "contract source limit reached" in no_paths.as_dict()["warnings"]
