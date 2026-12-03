"""The frozen chunking corpus: built from its spec, every golden passage inside its document, every file rendered."""

from __future__ import annotations

import json

from app.services.knowledge.eval.chunking_corpus import CORPUS_PATH, main
from app.services.knowledge.eval.golden import GOLDEN_DIR, load_golden_set
from tests.guards._support import REPO_ROOT


def _plain_text(document: dict) -> str:
    lines: list[str] = []
    for section in document["sections"]:
        lines.append(section["heading"])
        for block in section["blocks"]:
            lines.extend(block.get("texts") or block.get("items") or [block.get("text", "")])
            lines.extend(" ".join(row) for row in [block.get("header", []), *block.get("rows", [])])
    return "\n".join(lines).casefold()


def test_the_committed_corpus_and_golden_set_are_what_the_spec_builds():
    assert main([]) == 0


def test_every_passage_lies_in_its_own_document():
    golden = load_golden_set("chunking_docs")
    documents = {item["key"]: _plain_text(item) for item in json.loads(CORPUS_PATH.read_text())["documents"]}
    assert len(golden.queries) == 60
    assert {query.lang for query in golden.queries} == {"de", "en"}
    for query in golden.queries:
        assert query.passage.casefold() in documents[query.source], query.id


def test_every_source_has_its_rendered_file_and_titles_are_unique():
    golden = load_golden_set("chunking_docs")
    folder = REPO_ROOT / golden.corpus
    assert all((folder / source.file).is_file() for source in golden.sources.values())
    assert len({source.title for source in golden.sources.values()}) == len(golden.sources)
    assert (GOLDEN_DIR / "chunking_corpus_spec.json").is_file()
