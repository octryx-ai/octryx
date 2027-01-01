from pathlib import Path

import pytest

from app.services.knowledge.sources.sync.git_history import file_history
from app.services.snapshot_graph import _publish


def test_file_history_does_not_expose_author_or_message():
    history = file_history(
        {
            "values": [
                {
                    "id": "a" * 40,
                    "message": "DEMO-123 private message",
                    "author": "user",
                    "committerTimestamp": 1700000000000,
                }
            ],
            "isLastPage": True,
        }
    )
    assert history["commits"] == [
        {"commit": "a" * 40, "date": "2023-11-14", "basis": "file_history", "references": ["DEMO-123"]}
    ]


def test_immutable_archive_rejects_unsafe_paths_and_replacements(tmp_path: Path):
    sha = "a" * 40
    with pytest.raises(ValueError):
        _publish(tmp_path, sha, {"../escape": b"x"}, {})
    tree = _publish(tmp_path, sha, {"src/main.py": b"first"}, {})
    with pytest.raises(ValueError):
        _publish(tmp_path, sha, {"src/main.py": b"second"}, {})
    assert (tree / "src/main.py").read_bytes() == b"first"


def test_managed_snapshot_keeps_unparsed_files_and_reference_columns(tmp_path, monkeypatch):
    from app.services.code_intelligence import storage_runtime
    from app.services.code_intelligence.graph_extractor import build_native_code_graph_payload
    from app.services.code_intelligence.indexing_snapshot import _build_snapshot

    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    root = tmp_path / "repo" / "project" / "repo" / ("c" * 40)
    root.mkdir(parents=True)
    (root / "guide.txt").write_text("Notes")
    (root / "app.yaml").write_text("driver:\n  memory: 12\n")
    (root / "patch.sql").write_text("CREATE INDEX sample_idx ON sample (item_code);")
    data = _build_snapshot(
        root,
        capabilities={},
        index_backend="native",
        semantic_backend="regex",
        structure_backend="regex",
        graph_backend="code_graph",
    )
    graph = build_native_code_graph_payload(repo_root=root, snapshot=data)
    kinds = {(n["kind"], n["label"]) for n in graph["nodes"]}
    assert {("file", "guide.txt"), ("config_key", "memory"), ("column_reference", "item_code")} <= kinds
    assert any(e["kind"] == "references" for e in graph["edges"])


def test_secondary_ticket_does_not_displace_the_subject():
    from types import SimpleNamespace

    from app.services.code_candidates import _anchors

    def ticket(number, score, owner="reader"):
        evidence = SimpleNamespace(
            repository=None, source_title=f"OPS-{number}: update", text="", evidence_key=str(number)
        )
        return SimpleNamespace(workspace_id=owner, hit=SimpleNamespace(evidence=evidence, relevance=score))

    result = SimpleNamespace(
        query_text="update OPS-30",
        evidence=[ticket(1, 0.8), ticket(2, 0.03), ticket(3, 0.02), ticket(30, 0.01), ticket(4, 0.99, "other")],
    )
    assert _anchors(result, "reader")[1] == {"OPS-1": "1", "OPS-30": "30"}
    for item in result.evidence:
        item.hit.relevance = None
    result.query_text = "update"
    assert list(_anchors(result, "reader")[1]) == ["OPS-1", "OPS-2", "OPS-3"]
