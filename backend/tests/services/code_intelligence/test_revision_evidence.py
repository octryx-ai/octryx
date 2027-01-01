"""A pinned commit becomes an unverified link only when it names one commit of one other repository."""

from __future__ import annotations

import hashlib
import json
import uuid

import pytest

from app.models import CodeGraphFile
from app.services.code_intelligence import contract_checkout, revision_evidence
from app.services.code_intelligence.revision_evidence import load_revision_evidence, revision_links
from app.services.code_intelligence.workspace_architecture import get_workspace_architecture
from app.services.code_intelligence.workspace_scope import load_workspace_scope
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio

HEAD, OTHER_HEAD, DEPLOY_HEAD = "a" * 40, "b" * 40, "d" * 40
PINNED = "abc1234" + "0" * 33
MANIFEST = "env:\n  - name: commit.any-part\n    value: 20260102030405-abc1234-main\npassword: sentinel\n"


@pytest.fixture
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(contract_checkout, "_code_intelligence_root", lambda: tmp_path)
    monkeypatch.setattr(revision_evidence, "repository_storage_dir", lambda key: tmp_path / key)
    return tmp_path


async def publish(db, storage, workspace, name, revision, files, commits=None):
    # Publish an archive with ``files``. ``commits`` names the commits in the history of each path.
    repo = await add_repository(db, workspace, name, provider="knowledge_snapshot")
    checkout = storage / repo.id / workspace / repo.id / revision
    repo.repo_root = str(checkout)
    nodes = {path: {"path": path, "node_type": "file"} for path in files}
    graph_repo, run, _ = await add_graph(db, repo, nodes, revision=revision)
    history = {}
    for path, text in files.items():
        data = text.encode()
        (checkout / path).parent.mkdir(parents=True, exist_ok=True)
        (checkout / path).write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        db.add(CodeGraphFile(
            id=str(uuid.uuid4()), run_id=run.id, graph_repository_id=graph_repo.id, file_path=path,
            language="resource", size_bytes=len(data), file_hash=digest))
        rows = [{"commit": key, "date": "2026-01-02", "references": [], "basis": "file_history"}
                for key in (commits or {}).get(path, [])]
        history[path] = {"digest": digest, "history": {"commits": rows, "warnings": []}}
    (storage / repo.id / f"history-{revision}.json").write_text(json.dumps({"revision": revision, "files": history}))
    await db.flush()
    return repo


async def read(db, workspace, *repos):
    return await load_workspace_scope(db, workspace_id=workspace, repository_ids=[repo.id for repo in repos])


async def test_every_file_of_the_pinned_commit_is_linked_from_the_manifest(db, storage):
    workspace = await add_workspace(db)
    deploy = await publish(db, storage, workspace, "deploy", DEPLOY_HEAD, {"env/dev.yaml": MANIFEST})
    api = await publish(
        db, storage, workspace, "api", HEAD, {"a.py": "a", "b.py": "b", "c.py": "c"},
        {"a.py": [HEAD, PINNED], "b.py": [PINNED], "c.py": [HEAD]})

    links = await revision_links(db, await read(db, workspace, deploy, api))

    assert links == [
        {"kind": "revision_link", "code": "revision_pin", "repository": deploy.id, "path": "env/dev.yaml",
         "revision": DEPLOY_HEAD, "related_repository": api.id, "related_path": path, "commit": PINNED, "count": 2}
        for path in ("a.py", "b.py")
    ]
    result = await get_workspace_architecture(db, workspace_id=workspace, repository_ids=[api.id, deploy.id])
    paths = {row["id"]: (row["repository"], row["path"]) for row in result["files"]}
    assert (result["status"], result["limits_reached"]) == ("ready", [])
    assert [(paths[row["source"]], paths[row["target"]]) for row in result["links"]] == [
        ((deploy.id, "env/dev.yaml"), (api.id, "a.py")), ((deploy.id, "env/dev.yaml"), (api.id, "b.py"))]
    assert {(row["count"], row["verified"], *row["relations"]) for row in result["links"]} == {
        (1, False, "revision_pin")}
    assert "sentinel" not in json.dumps([links, result])


async def test_a_published_head_without_file_history_has_no_related_path(db, storage):
    workspace = await add_workspace(db)
    deploy = await publish(db, storage, workspace, "deploy", DEPLOY_HEAD, {"dev.yml": MANIFEST})
    api = await publish(db, storage, workspace, "api", PINNED, {"a.py": "a"})
    (link,) = await revision_links(db, await read(db, workspace, deploy, api))
    assert (link["related_repository"], link["commit"]) == (api.id, PINNED)
    assert not {"related_path", "count"} & set(link)
    result = await get_workspace_architecture(db, workspace_id=workspace, repository_ids=[deploy.id, api.id])
    assert result["links"] == []


async def test_ambiguous_unknown_and_own_commits_give_no_link(db, storage):
    workspace = await add_workspace(db)
    deploy = await publish(db, storage, workspace, "deploy", DEPLOY_HEAD, {"dev.yaml": MANIFEST})
    api = await publish(db, storage, workspace, "api", HEAD, {"a.py": "a"}, {"a.py": [PINNED]})
    fork = await publish(db, storage, workspace, "fork", OTHER_HEAD, {"a.py": "a"}, {"a.py": [PINNED]})
    bare = await publish(db, storage, workspace, "bare", "c" * 40, {"a.py": "a"})
    own = await publish(db, storage, workspace, "own", "e" * 40, {"x.yaml": MANIFEST}, {"x.yaml": [PINNED]})

    ambiguous = await load_revision_evidence(db, await read(db, workspace, deploy, api, fork))
    assert (ambiguous.links, ambiguous.ambiguous_pins, ambiguous.unresolved_pins) == ((), 1, 0)
    unknown = await load_revision_evidence(db, await read(db, workspace, deploy, bare))
    assert (unknown.links, unknown.ambiguous_pins, unknown.unresolved_pins) == ((), 0, 1)
    assert await revision_links(db, await read(db, workspace, own, bare)) == []
    # The other repository is not selected, so it is neither read nor named.
    assert await revision_links(db, await read(db, workspace, deploy)) == []


async def test_changed_files_and_untrusted_histories_are_not_evidence(db, storage):
    workspace = await add_workspace(db)
    deploy = await publish(db, storage, workspace, "deploy", DEPLOY_HEAD, {"dev.yaml": MANIFEST})
    api = await publish(
        db, storage, workspace, "api", HEAD, {"a.py": "a", "b.py": "b"}, {"a.py": [PINNED], "b.py": [PINNED]})
    scope = await read(db, workspace, deploy, api)
    index = storage / api.id / f"history-{HEAD}.json"
    history = json.loads(index.read_text())

    history["files"]["a.py"]["digest"] = "0" * 64
    index.write_text(json.dumps(history))
    assert [(row["related_path"], row["count"]) for row in await revision_links(db, scope)] == [("b.py", 1)]
    index.write_text(json.dumps({**history, "revision": OTHER_HEAD}))
    assert await revision_links(db, scope) == []
    index.write_text("[]")
    assert await revision_links(db, scope) == []

    index.write_text(json.dumps(history))
    (storage / deploy.id / workspace / deploy.id / DEPLOY_HEAD / "dev.yaml").write_text(MANIFEST + "later: 1\n")
    assert await revision_links(db, scope) == []


@pytest.mark.parametrize(("gap", "limit"), [
    ("corrupt", "history_unavailable"), ("missing", "history_unavailable"), ("oversized", "history_limit")])
async def test_an_unread_history_leaves_no_pin_unique(db, storage, monkeypatch, gap, limit):
    workspace = await add_workspace(db)
    deploy = await publish(db, storage, workspace, "deploy", DEPLOY_HEAD, {"dev.yaml": MANIFEST})
    api = await publish(db, storage, workspace, "api", HEAD, {"a.py": "a"}, {"a.py": [PINNED]})
    fork = await publish(db, storage, workspace, "fork", OTHER_HEAD, {"a.py": "a"}, {"a.py": [PINNED]})
    index = storage / fork.id / f"history-{OTHER_HEAD}.json"
    if gap == "missing":
        index.unlink()
    elif gap == "corrupt":
        index.write_text("{")
    else:
        monkeypatch.setattr(revision_evidence, "MAX_HISTORY_BYTES", 10_000)
        index.write_text(index.read_text() + " " * 10_000)

    scope = await read(db, workspace, deploy, api, fork)
    evidence = await load_revision_evidence(db, scope)
    assert (evidence.links, evidence.ambiguous_pins, evidence.unresolved_pins) == ((), 0, 1)
    assert evidence.limits_reached == (limit,)
    result = await get_workspace_architecture(db, workspace_id=workspace, repository_ids=[deploy.id, api.id, fork.id])
    assert (result["status"], result["links"]) == ("partial", [])

    records = {(deploy.id, DEPLOY_HEAD, "dev.yaml"): [{"pins": [PINNED[:7]]}]}
    archives = {repo.id: repo for repo in (deploy, api, fork)}
    universe = await revision_evidence.historical_index(scope, archives, records)
    assert universe.resolve(PINNED[:7]) == ("unknown", None)

    # Without the unread repository the same pin is unique again.
    assert len(await revision_links(db, await read(db, workspace, deploy, api))) == 1


async def test_a_manifest_with_windows_line_ends_is_read(db, storage):
    workspace = await add_workspace(db)
    text = "\ufeff" + MANIFEST.replace("\n", "\r\n")
    deploy = await publish(db, storage, workspace, "deploy", DEPLOY_HEAD, {"dev.yaml": text})
    api = await publish(db, storage, workspace, "api", HEAD, {"a.py": "a"}, {"a.py": [PINNED]})
    assert len(await revision_links(db, await read(db, workspace, deploy, api))) == 1


async def test_limits_keep_the_full_count_and_make_the_map_partial(db, storage, monkeypatch):
    workspace = await add_workspace(db)
    deploy = await publish(
        db, storage, workspace, "deploy", DEPLOY_HEAD, {"dev.yaml": MANIFEST, "prod.yaml": MANIFEST})
    names = ["a.py", "b.py", "c.py"]
    api = await publish(
        db, storage, workspace, "api", HEAD, dict.fromkeys(names, "x"), dict.fromkeys(names, [PINNED]))
    scope = await read(db, workspace, deploy, api)

    monkeypatch.setattr(revision_evidence, "MAX_FILES_PER_PIN", 2)
    evidence = await load_revision_evidence(db, scope)
    assert ([row["count"] for row in evidence.links], evidence.limits_reached) == ([3] * 4, ())
    monkeypatch.setattr(revision_evidence, "MAX_LINKS", 3)
    evidence = await load_revision_evidence(db, scope)
    assert (len(evidence.links), evidence.limits_reached) == (3, ("link_limit",))
    result = await get_workspace_architecture(db, workspace_id=workspace, repository_ids=[deploy.id, api.id])
    assert (result["status"], result["limits_reached"], len(result["links"])) == ("partial", ["edge_limit"], 3)


async def test_revision_clue_does_not_downgrade_a_verified_edge(db, storage):
    from octryx_code_intelligence.architecture import file_id

    from app.services.code_intelligence.workspace_architecture import _with_revision_links

    workspace = await add_workspace(db)
    deploy = await publish(db, storage, workspace, "deploy", DEPLOY_HEAD, {"env/dev.yaml": MANIFEST})
    api = await publish(db, storage, workspace, "service", HEAD, {"a.py": "a"}, {"a.py": [PINNED]})
    scope = await read(db, workspace, deploy, api)
    source = file_id((deploy.id, DEPLOY_HEAD, "env/dev.yaml"))
    target = file_id((api.id, HEAD, "a.py"))
    edge = {"source": source, "target": target, "verified": True, "relations": ["imports"], "count": 3}
    result = _with_revision_links(scope, [{"id": source}, {"id": target}], [edge], await revision_links(db, scope))
    assert result == [{**edge, "relations": ["imports", "revision_pin"]}]


async def test_historical_commit_also_present_in_unreviewed_fork(db, storage):
    from octryx_code_intelligence.historical_insights import historical_insights

    workspace = await add_workspace(db)
    deploy = await publish(db, storage, workspace, "deploy", DEPLOY_HEAD, {"env/dev.yaml": MANIFEST})
    service = await publish(db, storage, workspace, "service", HEAD, {"a.py": "a"}, {"a.py": [PINNED]})
    fork = await publish(db, storage, workspace, "fork", OTHER_HEAD, {"b.py": "b"}, {"b.py": [PINNED]})
    records = {
        (deploy.id, DEPLOY_HEAD, "env/dev.yaml"): [
            {"commit": DEPLOY_HEAD, "basis": "first_parent", "pins": [PINNED[:7]]}
        ],
        (service.id, PINNED, "a.py"): [{"commit": PINNED, "basis": "first_parent"}],
    }
    for repos, expected in [([deploy, service], 1), ([deploy, service, fork], 0)]:
        scope = await read(db, workspace, *repos)
        universe = await revision_evidence.historical_index(scope, {r.id: r for r in repos}, records)
        assert len([i for i in historical_insights(records, universe) if i["kind"] == "revision_link"]) == expected
