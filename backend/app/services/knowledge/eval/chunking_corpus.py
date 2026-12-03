"""The frozen chunking corpus: synthetic German and English documents and their golden questions, built from a spec."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

from .golden import GOLDEN_DIR

SPEC_PATH = GOLDEN_DIR / "chunking_corpus_spec.json"
CORPUS_PATH = GOLDEN_DIR / "chunking_corpus.json"
GOLDEN_PATH = GOLDEN_DIR / "chunking_docs.json"
CORPUS_DIR = "backend/tests/fixtures/knowledge_chunking"
EXTENSIONS = {"pdf": "pdf", "pdf2col": "pdf", "docx": "docx", "pptx": "pptx"}
SEED = 3031
LANGUAGES = ("en", "de")
USAGE = """Writes golden/chunking_corpus.json (the documents scripts/render_chunking_corpus.py renders as PDF, DOCX
and PPTX) and golden/chunking_docs.json (the golden set); without --write it checks that both match the spec."""
# A filler block of n is n paragraphs of this many sentences: long enough that a section spans several chunks.
FILLER_SENTENCES = (3, 6)
# A German variant of a value (``cause_de``) takes the same pick as its base value, so both name the same fact.
_GERMAN_SUFFIX = "_de"


def _picks(values: dict[str, list[str]], rng: random.Random) -> dict[str, str]:
    chosen: dict[str, int] = {key: rng.randrange(len(options)) for key, options in values.items()
                              if not key.endswith(_GERMAN_SUFFIX)}
    picks = {key: values[key][index] for key, index in chosen.items()}
    for key, options in values.items():
        if key.endswith(_GERMAN_SUFFIX):
            picks[key] = options[chosen[key.removesuffix(_GERMAN_SUFFIX)]]
    return picks


def _cell(value: str, lang: str, picks: dict[str, str]) -> str:
    english, _, german = value.partition("|")
    return (german if lang == "de" and german else english).format(**picks)


def _block(raw: list[Any], lang: str, picks: dict[str, str], filler: list[str], rng: random.Random) -> dict[str, Any]:
    kind = raw[0]
    if kind == "filler":
        return {"kind": "paragraphs", "texts": [" ".join(rng.sample(filler, rng.randint(*FILLER_SENTENCES)))
                                                for _ in range(raw[1])]}
    if kind == "p":
        return {"kind": "p", "text": raw[1][lang].format(**picks)}
    if kind == "list":
        return {"kind": "list", "items": [item.format(**picks) for item in raw[1][lang]]}
    return {"kind": "table", "header": raw[1][lang], "rows": [[_cell(cell, lang, picks) for cell in row]
                                                               for row in raw[2]]}


def _document(spec: dict[str, Any], lang: str, rng: random.Random, filler: list[str]) -> tuple[dict, dict, list]:
    picks = _picks(spec["values"], rng)
    key = f"{lang}-{spec['topic']}"
    sections = [{"heading": section["heading"][lang],
                 "blocks": [_block(raw, lang, picks, filler, rng) for raw in section["blocks"]]}
                for section in spec["sections"]]
    document = {"key": key, "lang": lang, "format": spec["format"], "title": spec["title"][lang],
                "sections": sections}
    source = {"file": f"{key}.{EXTENSIONS[spec['format']]}", "title": spec["title"][lang], "url": "",
              "products": "example", "version": None}
    queries = [{"lang": lang, "question": item[lang][0].format(**picks), "source": key,
                "passage": item[lang][1].format(**picks)} for item in spec["questions"]]
    return document, source, queries


def build(seed: int = SEED) -> tuple[dict[str, Any], dict[str, Any]]:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    rng = random.Random(seed)
    documents: list[dict[str, Any]] = []
    sources: dict[str, dict[str, Any]] = {}
    queries: list[dict[str, Any]] = []
    for lang in LANGUAGES:
        for item in spec["documents"]:
            document, source, asked = _document(item, lang, rng, spec["filler"][lang])
            documents.append(document)
            sources[document["key"]] = source
            queries.extend(asked)
    numbered = [{"id": f"c{index:02d}", **query} for index, query in enumerate(queries, start=1)]
    corpus = {"version": 1, "seed": seed, "company": spec["company"], "documents": documents}
    golden = {"corpus": CORPUS_DIR, "sources": sources, "queries": numbered}
    return corpus, golden


def _rendered(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, epilog=USAGE)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    corpus, golden = build()
    outputs = {CORPUS_PATH: _rendered(corpus), GOLDEN_PATH: _rendered(golden)}
    if args.write:
        for path, text in outputs.items():
            path.write_text(text, encoding="utf-8")
        return 0
    return 0 if all(Path(path).read_text(encoding="utf-8") == text for path, text in outputs.items()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
