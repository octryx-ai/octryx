from __future__ import annotations

import json

import pytest

from octryx_claude.codemap import build_map, dump
from octryx_claude.codemap.adapter import LinkContext
from octryx_claude.codemap.python import ADAPTER as PYTHON
from tests.codemap_support import by_id, fixture_copy, write


class FakeAdapter:
    name = "fake"
    version = 1
    language = "fakelang"

    def __init__(self) -> None:
        self.parsed: list[str] = []

    def matches(self, path: str) -> bool:
        return path.endswith(".fake")

    def is_test(self, path: str) -> bool:
        return path.rpartition("/")[2].startswith("check_")

    def parse(self, path: str, source: bytes) -> dict:
        self.parsed.append(path)
        symbols, imports, calls = [], [], []
        for line, text in enumerate(source.decode().splitlines(), start=1):
            word, _, name = text.partition(" ")
            if word == "def":
                symbols.append({"id": f"{path}#{name}", "path": path, "line": line, "end_line": line,
                                "kind": "function", "name": name})
            elif word == "use":
                imports.append({"file": path, "line": line, "target_text": name})
            elif word == "call":
                calls.append({"caller": symbols[-1]["id"], "line": line, "name": name})
        return {"parse": "ok", "symbols": symbols, "imports": imports, "facts": {"calls": calls} if calls else {}}

    def restore(self, path: str, facts: dict, symbols: list[dict], imports: list[dict]) -> dict:
        return {"symbols": symbols, "facts": facts,
                "imports": [{key: record[key] for key in ("file", "line", "target_text")} for record in imports]}

    def link(self, parsed: dict[str, dict], context: LinkContext) -> dict[str, list[dict]]:
        names = {symbol["name"]: symbol["id"] for item in parsed.values() for symbol in item.get("symbols", [])}
        imports = [{**record, "resolution": "resolved" if record["target_text"] in parsed else "unresolved"}
                   for item in parsed.values() for record in item.get("imports", [])]
        calls = [{"caller": call["caller"], "line": call["line"], "text": call["name"], "resolution": "resolved",
                  "callee": names[call["name"]]}
                 for item in parsed.values() for call in item.get("facts", {}).get("calls", [])
                 if call["name"] in names]
        tests = [{"id": f"{symbol['path']}::{symbol['name']}", "file": symbol["path"], "symbol": symbol["id"],
                  "framework": "fake"} for path, item in parsed.items() if self.is_test(path)
                 for symbol in item.get("symbols", [])]
        return {"imports": imports, "calls": calls, "tests": tests}


def _with_fake_files(tmp_path):
    root = fixture_copy(tmp_path)
    write(root, "web/lib.fake", "def render\ncall escape\ndef escape\n")
    write(root, "web/check_lib.fake", "use web/lib.fake\ndef check_render\ncall render\n")
    return root


def _without(code_map: dict, adapter: str) -> dict:
    keep = {record["path"] for record in code_map["files"] if record.get("adapter") != adapter}
    return {key: [item for item in code_map[key] if item.get("path", item.get("file", "")) in keep]
            for key in ("symbols", "imports", "routes", "tests")}


def test_a_second_language_plugs_in_through_its_adapter_alone(tmp_path):
    root = _with_fake_files(tmp_path)
    fake = FakeAdapter()
    code_map = build_map(root, adapters=[PYTHON, fake])
    files = by_id(code_map["files"], "path")
    assert files["web/lib.fake"]["adapter"] == "fake" and files["web/lib.fake"]["language"] == "fakelang"
    assert files["web/lib.fake"]["role"] == "src" and files["web/check_lib.fake"]["role"] == "test"
    assert {"web/lib.fake#render", "web/lib.fake#escape"} <= set(by_id(code_map["symbols"]))
    calls = {(call["caller"], call["callee"]) for call in code_map["calls"] if call["caller"].startswith("web/")}
    assert calls == {("web/lib.fake#render", "web/lib.fake#escape"),
                     ("web/check_lib.fake#check_render", "web/lib.fake#render")}
    assert by_id(code_map["tests"])["web/check_lib.fake::check_render"]["framework"] == "fake"
    assert set(code_map["facts"]) == {"python@2", "fake@1"}
    assert _without(code_map, "fake") == _without(build_map(root), "fake")


def test_an_adapter_reuses_its_own_unchanged_files_from_a_previous_map(tmp_path):
    root = _with_fake_files(tmp_path)
    first = build_map(root, adapters=[PYTHON, FakeAdapter()])
    fake = FakeAdapter()
    again = build_map(root, previous=json.loads(dump(first)), adapters=[PYTHON, fake])
    assert fake.parsed == [] and dump(again) == dump(first)
    write(root, "web/lib.fake", "def render\n")
    build_map(root, previous=json.loads(dump(first)), adapters=[PYTHON, fake])
    assert fake.parsed == ["web/lib.fake"]
    newer = FakeAdapter()
    newer.version = 2
    build_map(root, previous=json.loads(dump(first)), adapters=[PYTHON, newer])
    assert sorted(newer.parsed) == ["web/check_lib.fake", "web/lib.fake"]


def test_without_an_adapter_a_language_is_listed_but_never_parsed_or_called_a_test(tmp_path):
    root = _with_fake_files(tmp_path)
    fake_only = build_map(root, adapters=[FakeAdapter()])
    files = by_id(fake_only["files"], "path")
    assert "adapter" not in files["app/text.py"] and files["app/text.py"]["role"] == "src"
    assert files["tests/test_items.py"]["role"] == "src" and "parse" not in files["tests/test_items.py"]
    assert all(symbol["path"].startswith("web/") for symbol in fake_only["symbols"])
    assert set(fake_only["facts"]) == {"fake@1"}
    assert by_id(build_map(root)["files"], "path")["web/lib.fake"]["role"] == "other"


def test_an_adapter_that_returns_a_section_the_map_does_not_have_is_refused(tmp_path):
    class Wrong(FakeAdapter):
        def link(self, parsed, context):
            return {"widgets": []}

    with pytest.raises(ValueError, match="widgets"):
        build_map(_with_fake_files(tmp_path), adapters=[Wrong()])


def test_only_an_adapter_with_a_coverage_hook_turns_a_report_into_edges(tmp_path):
    root = _with_fake_files(tmp_path)
    context = ["web/check_lib.fake::check_render|run"]
    report = {"files": {"web/lib.fake": {"contexts": {"1": context}},
                        "app/text.py": {"contexts": {"2": ["tests/test_items.py::test_create_and_read|run"]}}}}
    fake = FakeAdapter()
    assert not hasattr(fake, "coverage_edges")
    covered = [edge for edge in build_map(root, coverage=report, adapters=[PYTHON, fake])["test_edges"]
               if edge["source"] == "coverage"]
    assert covered == [{"source": "coverage", "symbol": "app/text.py#normalize_name",
                        "test": "tests/test_items.py::test_create_and_read"}]
    assert [edge for edge in build_map(root, coverage=report, adapters=[fake])["test_edges"]
            if edge["source"] == "coverage"] == []
