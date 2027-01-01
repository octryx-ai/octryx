"""An outline names the parser that produced it, in the stored index and on demand."""

import json

import pytest
from octryx_code_intelligence.native import outline_java

from app.services.code_intelligence import outline_queries, structure
from app.services.code_intelligence.graph_extractor import build_native_code_graph_payload

JAVA = "package demo;\npublic class A {\n  public String run() { return null; }\n}\n"


@pytest.fixture(params=["tree-sitter", "java_regex"])
def parser_name(request, monkeypatch):
    if request.param == "java_regex":
        monkeypatch.setattr(outline_java, "TreeSitterParser", None)
    else:
        pytest.importorskip("tree_sitter_java")
    return request.param


async def _no_tree(_path):
    return None


@pytest.mark.asyncio
async def test_the_structure_index_names_the_java_parser(tmp_path, monkeypatch, parser_name):
    (tmp_path / "A.java").write_text(JAVA)
    output = tmp_path / "out"
    output.mkdir()
    monkeypatch.setattr(structure, "_structure_artifact_dir", lambda _repository_id: output)
    result = await structure._maybe_build_structure_index(
        repository_id="repo",
        repo_root=tmp_path,
        snapshot={"files": [{"path": "A.java", "language": "java"}]},
        python_outline_builder=lambda _path, _text: [],
        java_outline_builder=outline_java.java_outline,
        symbol_outline_builder=lambda **_kwargs: [],
        tree_outline_builder=_no_tree,
    )
    with open(result["index_path"], encoding="utf-8") as stream:
        [entry] = json.load(stream)["files"]
    assert entry["backend"] == parser_name
    assert {row["backend"] for row in entry["outline"]} == {parser_name}


@pytest.mark.asyncio
async def test_an_outline_on_demand_names_the_java_parser(tmp_path, monkeypatch, parser_name):
    (tmp_path / "A.java").write_text(JAVA)

    async def snapshot(**_kwargs):
        return {"repository": {}, "snapshot": {"repo_root": str(tmp_path)}}

    monkeypatch.setattr(outline_queries, "get_repository_snapshot", snapshot)
    result = await outline_queries.get_file_outline(
        db=None, repository_id=None, cwd=tmp_path, project_id=None, file_path="A.java"
    )
    assert result["structure_backend"] == parser_name
    assert [row["name"] for row in result["outline"]] == ["A", "run"]


def test_the_code_graph_names_the_java_parser(tmp_path, parser_name):
    (tmp_path / "A.java").write_text(JAVA)
    graph = build_native_code_graph_payload(
        repo_root=tmp_path, snapshot={"files": [{"path": "A.java", "language": "java"}]}
    )
    symbols = [row for row in graph["nodes"] if row["label"] in {"A", "run"}]
    assert {row["metadata"]["extractor"] for row in symbols} == {parser_name}
