"""The code map is deterministic, reuses unchanged files, reads coverage contexts and says when it is cut."""

from __future__ import annotations

import json
import os
import random
import subprocess
from pathlib import Path

from octryx_claude.codemap import MAP_VERSION, build_map, dump, files, schema
from octryx_claude.codemap import __main__ as codemap_cli
from octryx_claude.codemap.python import frontend as python_frontend
from tests.codemap_support import EXPECTED, by_id, fixture_copy, write

# Set to rewrite the checked-in expected map (indented for review) after an intended change; review its diff.
REGENERATE = "OCTRYX_MAP_REGENERATE"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                           "commit.gpgsign=false", *args], cwd=root, check=True, capture_output=True,
                          text=True).stdout.strip()


def _counting(monkeypatch) -> list[str]:
    parsed: list[str] = []
    original = python_frontend.parse_file

    def counted(path, source, **kwargs):
        parsed.append(path)
        return original(path, source, **kwargs)

    monkeypatch.setattr(python_frontend, "parse_file", counted)
    return parsed


def _python_files(code_map: dict) -> int:
    return sum(1 for record in code_map["files"] if record["path"].endswith(".py"))


def test_the_fixture_map_equals_the_checked_in_expected_map(tmp_path):
    built = dump(build_map(fixture_copy(tmp_path)))
    if os.environ.get(REGENERATE):
        EXPECTED.write_text(json.dumps(json.loads(built), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert built == dump(json.loads(EXPECTED.read_text(encoding="utf-8")))
    assert json.loads(built)["version"] == json.loads(built)["schema_version"] == MAP_VERSION == 1


def test_two_builds_give_the_same_bytes_whatever_order_the_files_are_listed_in(tmp_path, monkeypatch):
    root = fixture_copy(tmp_path)
    first = dump(build_map(root))
    assert dump(build_map(root)) == first
    listed = files.list_files

    def shuffled(base):
        names, mode = listed(base)
        random.Random(7).shuffle(names)
        return names, mode

    monkeypatch.setattr(files, "list_files", shuffled)
    assert dump(build_map(root)) == first
    assert dump(json.loads(first)) == first


def test_a_git_work_tree_maps_the_same_facts_and_its_fingerprint_follows_tree_and_changes(tmp_path):
    root = fixture_copy(tmp_path)
    plain = build_map(root)
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    tracked = build_map(root)
    assert tracked["listing"] == "git" and plain["listing"] == "folder"
    for key in ("files", "symbols", "imports", "calls", "routes", "tests", "test_edges"):
        assert tracked[key] == plain[key], key
    assert build_map(root)["fingerprint"] == tracked["fingerprint"]
    write(root, "app/extra.py", "def extra() -> int:\n    return 1\n")
    untracked = build_map(root)
    assert untracked["fingerprint"] != tracked["fingerprint"]
    assert "app/extra.py#extra" in by_id(untracked["symbols"])
    write(root, ".gitignore", "ignored.py\n")
    write(root, "ignored.py", "def hidden() -> None:\n    return None\n")
    assert "ignored.py" not in by_id(build_map(root)["files"], "path")


def test_an_incremental_build_reparses_only_changed_files_and_equals_a_full_build(tmp_path, monkeypatch):
    root = fixture_copy(tmp_path)
    first = build_map(root)
    previous = json.loads(dump(first))
    parsed = _counting(monkeypatch)
    again = build_map(root, previous=previous)
    assert parsed == [] and dump(again) == dump(first)
    write(root, "app/legacy_text.py", "def slugify(name: str) -> str:\n    return name.upper()\n\n\n"
                                      "def title(name: str) -> str:\n    return name.title()\n")
    changed = build_map(root, previous=previous)
    assert parsed == ["app/legacy_text.py"]
    assert "app/legacy_text.py#title" in by_id(changed["symbols"])
    old = by_id(first["symbols"])["app/legacy_text.py#slugify"]
    new = by_id(changed["symbols"])["app/legacy_text.py#slugify"]
    assert new["content_hash"] != old["content_hash"] and new["signature_hash"] == old["signature_hash"]
    parsed.clear()
    assert dump(build_map(root)) == dump(changed) and len(parsed) == _python_files(changed)


def test_a_previous_map_of_another_version_is_never_reused(tmp_path, monkeypatch):
    root = fixture_copy(tmp_path)
    previous = {**build_map(root), "version": MAP_VERSION + 1}
    parsed = _counting(monkeypatch)
    build_map(root, previous=previous)
    assert len(parsed) == _python_files(previous) == 15


def test_moving_a_function_keeps_its_content_hash(tmp_path):
    root = fixture_copy(tmp_path)
    before = by_id(build_map(root)["symbols"])["app/text.py#normalize_name"]
    source = (root / "app/text.py").read_text(encoding="utf-8")
    write(root, "app/text.py", "\n\n\nVERSION = 2\n\n\n" + source)
    after = by_id(build_map(root)["symbols"])["app/text.py#normalize_name"]
    assert after["line"] == before["line"] + 6
    assert after["content_hash"] == before["content_hash"]


def test_coverage_contexts_map_covered_lines_to_the_innermost_symbol(tmp_path):
    root = fixture_copy(tmp_path)
    report = {"files": {
        "app/services/items.py": {"contexts": {
            "11": ["tests/test_items.py::test_create_and_read|run"],
            "35": ["tests/test_items.py::test_store_saves|run", ""],
            "7": ["tests/test_items.py::test_create_and_read|setup"]}},
        str(root / "app/text.py"): {"contexts": {"2": ["tests/test_items.py::test_create_and_read|run"]}},
        "/elsewhere/app/text.py": {"contexts": {"6": ["tests/test_items.py::test_create_and_read|run"]}},
        "tests/test_items.py": {"contexts": {"10": ["tests/test_items.py::test_create_and_read|run"]}}}}
    report_file = tmp_path / "coverage.json"
    report_file.write_text(json.dumps(report), encoding="utf-8")
    code_map = build_map(root, coverage=report_file)
    covered = sorted((edge["test"], edge["symbol"]) for edge in code_map["test_edges"] if edge["source"] == "coverage")
    assert covered == [("tests/test_items.py::test_create_and_read", "app/services/items.py#create_item"),
                       ("tests/test_items.py::test_create_and_read", "app/text.py#normalize_name"),
                       ("tests/test_items.py::test_store_saves", "app/services/items.py#ItemStore.save")]
    assert build_map(root, coverage=tmp_path / "missing.json")["test_edges"] == build_map(root)["test_edges"]


def test_over_the_file_cap_the_map_is_cut_and_names_what_it_left_out(tmp_path, monkeypatch):
    root = fixture_copy(tmp_path)
    monkeypatch.setattr(schema, "MAX_FILES", 5)
    code_map = build_map(root)
    listed, _mode = files.list_files(root)
    assert code_map["cut"] is True and [item["path"] for item in code_map["files"]] == listed[:5]
    assert code_map["left_out"] == {"files": len(listed) - 5, "first": listed[5],
                                    "rule": "files after the first 5 in path order"}
    assert all(record["path"] in listed[:5] for record in code_map["symbols"])
    monkeypatch.setattr(schema, "MAX_FILES", 8000)
    assert build_map(root)["cut"] is False and "left_out" not in build_map(root)


def test_a_file_that_does_not_parse_or_is_too_large_is_listed_with_its_state(tmp_path, monkeypatch):
    root = fixture_copy(tmp_path)
    write(root, "app/broken.py", "def broken(:\n")
    write(root, "app/large.py", "VALUE = 1\n" * 20)
    monkeypatch.setattr(schema, "MAX_PARSE_BYTES", 100)
    states = {record["path"]: record.get("parse") for record in build_map(root)["files"]}
    assert states["app/broken.py"] == "syntax_error" and states["app/large.py"] == "too_large"
    assert states["app/legacy_text.py"] == "ok" and states["pyproject.toml"] is None


def test_the_command_line_writes_the_canonical_map_and_refuses_a_missing_folder(tmp_path, capsys):
    root = fixture_copy(tmp_path)
    out = tmp_path / "map.json"
    assert codemap_cli.main(["build", str(tmp_path), "--app-folder", root.name, "--out", str(out)]) == 0
    assert out.read_bytes() == dump(build_map(root))
    assert codemap_cli.main(["build", str(tmp_path / "missing")]) == 2
    assert "not a folder" in capsys.readouterr().err


def test_the_fingerprint_hashes_an_untracked_link_as_its_target_text_and_never_reads_through_it(tmp_path):
    root = fixture_copy(tmp_path)
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret one", encoding="utf-8")
    os.symlink(outside, root / "app" / "linked.txt")
    os.mkfifo(tmp_path / "pipe")
    os.symlink(tmp_path / "pipe", root / "app" / "piped")
    first = build_map(root)
    assert {"app/linked.txt", "app/piped"}.isdisjoint(by_id(first["files"], "path"))
    outside.write_text("secret two", encoding="utf-8")
    assert build_map(root)["fingerprint"] == first["fingerprint"]
    (root / "app" / "linked.txt").unlink()
    os.symlink(tmp_path / "elsewhere.txt", root / "app" / "linked.txt")
    assert build_map(root)["fingerprint"] != first["fingerprint"]


def test_a_file_too_deep_for_the_parser_is_recorded_and_the_build_goes_on(tmp_path, monkeypatch):
    root = fixture_copy(tmp_path)
    write(root, "app/deep.py", "VALUE = 1\n")
    write(root, "app/huge.py", "VALUE = 2\n")
    parse = python_frontend.ast.parse
    failures = {"app/deep.py": RecursionError, "app/huge.py": MemoryError}

    def failing(source, filename="<unknown>", *args, **kwargs):
        if filename in failures:
            raise failures[filename]
        return parse(source, filename, *args, **kwargs)

    monkeypatch.setattr(python_frontend.ast, "parse", failing)
    code_map = build_map(root)
    states = {record["path"]: record.get("parse") for record in code_map["files"]}
    assert states["app/deep.py"] == "too_deep" and states["app/huge.py"] == "out_of_memory"
    assert states["app/text.py"] == "ok" and "app/text.py#slugify" in by_id(code_map["symbols"])
