from __future__ import annotations

import importlib.util
import json
import subprocess
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
EVAL = ROOT / "tools" / "eval" / "cx1"
LAUNCHER = ROOT / "clients" / "octryx-claude"


def _module(name: str):
    spec = importlib.util.spec_from_file_location(f"cx1_{name}", EVAL / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


measure = _module("measure")
seeded = _module("seeded")


def test_the_measured_files_are_as_they_were_frozen():
    # A task or case is never edited to fit a result; a wrong one is dropped and named in the report.
    assert measure.frozen_problems() == []


def test_f4_to_f9_are_six_python_and_typescript_fixes_measured_from_their_parents():
    tasks = measure.load_tasks(EVAL / "tasks" / "f4_f9.json")
    assert [task["id"][:2] for task in tasks] == ["F4", "F5", "F6", "F7", "F8", "F9"]
    assert {task["language"] for task in tasks} == {"python", "typescript"}
    for task in tasks:
        assert task["base"] == f"{task['fix']}^" and task["primary"] in task["real"], task["id"]
        assert task["title"] and task["description"] and task["folder"], task["id"]


def test_the_seeded_cases_cover_the_planned_defects_and_clean_changes():
    cases = seeded.load()
    assert Counter(case["category"] for case in cases["defects"]) == cases["categories"]
    assert sum(cases["categories"].values()) == 10 and len(cases["clean"]) == 5
    assert all(case["edits"] and case["expected"] for case in cases["defects"])
    assert all(case["expected"] == [] for case in cases["clean"])


def test_every_seeded_edit_applies_once_at_its_commit():
    commits = {case["commit"] for case in seeded.load()["defects"]}
    missing = [commit for commit in commits
               if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"]).returncode]
    if missing:
        pytest.skip(f"a shallow clone without {len(missing)} of the seeded commits")
    assert seeded.problems(ROOT, seeded.load()) == []


def _log(path: Path, *names: str) -> Path:
    lines = [json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": name, "input": {"pattern": "x"} if name == "Bash" else {}}]}}) for name in names]
    lines.append(json.dumps({"type": "result", "num_turns": 3, "duration_ms": 1500,
                             "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 2}}))
    path.write_text("\n".join(lines) + "\n")
    return path


def test_metrics_count_the_calls_before_the_first_edit(tmp_path):
    found = measure.metrics(_log(tmp_path / "run.jsonl", "Grep", "Read", "Edit", "Read"))
    assert (found["tools_before_edit"], found["search_before_edit"], found["tools_total"]) == (2, 2, 4)
    assert (found["edited"], found["input_tokens"], found["duration_s"]) == (True, 15, 1.5)
    assert measure.metrics(_log(tmp_path / "none.jsonl", "Grep"))["edited"] is False


def test_recall_is_read_from_the_paths_the_pack_names():
    text = ("- `upload` backend/app/http_multipart_route.py:12; called from backend/app/main.py:40\n"
            "- tests/test_upload.py::test_refused\n- GET /api/v1/x -> `h` backend/app/routes.py:9 [no dependencies]")
    assert measure.pack_paths(text, None) == ["backend/app/http_multipart_route.py", "backend/app/main.py",
                                              "backend/app/routes.py", "tests/test_upload.py"]
    assert measure.pack_paths(text, {"paths": ["b.py", "a.py"]}) == ["a.py", "b.py"]
    task = {"primary": "backend/app/http_multipart_route.py", "real": ["backend/app/http_multipart_route.py", "x.py"]}
    assert measure.recall(task, measure.pack_paths(text, None)) == {"primary": True, "real": 0.5}


def test_the_acceptance_compares_the_pack_arm_with_plain_and_the_baseline_recall():
    def results(plain: int, pack: int, primary: bool) -> dict:
        arms = (("plain", plain), ("pack", pack))
        runs = {f"F4/{arm}/0": {"tools_before_edit": calls, "search_before_edit": 0, "input_tokens": 0,
                                "duration_s": 0, "tools_total": calls} for arm, calls in arms}
        return {"runs": runs, "packs": {"F4": {"recall": {"primary": primary, "real": 1.0}}}}

    assert measure.acceptance(results(10, 7, True), results(10, 9, True))["ok"]
    assert not measure.acceptance(results(10, 9, True), None)["checks"]["calls_before_edit"]["ok"]
    assert not measure.acceptance(results(2, 5, True), None)["checks"]["no_task_worse_than_plain"]["ok"]
    assert not measure.acceptance(results(10, 5, False), results(10, 9, True))["checks"]["recall"]["ok"]


def _scratch_repository(root: Path) -> None:
    (root / "app").mkdir(parents=True)
    (root / "app" / "uploads.py").write_text("def refuse_upload(token):\n    return not token\n")
    (root / "app" / "routes.py").write_text("from app.uploads import refuse_upload\n\n\n"
                                            "def post_upload(token):\n    return refuse_upload(token)\n")
    for args in (("init", "-q"), ("add", "."), ("-c", "user.email=eval@example.test", "-c", "user.name=eval",
                                                 "commit", "-qm", "base")):
        subprocess.run(["git", "-C", str(root), *args], check=True)


def test_the_stub_runs_plain_against_the_pack_without_a_model(tmp_path):
    repository = tmp_path / "repository"
    _scratch_repository(repository)
    tasks = tmp_path / "tasks.json"
    tasks.write_text(json.dumps({"tasks": [{
        "id": "S1", "base": "HEAD", "folder": "app", "area": "app", "real": ["app/uploads.py"],
        "primary": "app/uploads.py", "title": "Refuse an upload without a token",
        "description": "refuse_upload should refuse an upload whose token is missing."}]}))
    out = tmp_path / "results.json"
    measure.main(["run", "--launcher", str(LAUNCHER), "--tasks", str(tasks), "--agent", "stub", "--runs", "2",
                  "--worktree", str(repository), "--out", str(out)])
    results = json.loads(out.read_text())
    assert sorted(results["runs"]) == ["S1/pack/0", "S1/pack/1", "S1/plain/0", "S1/plain/1"]
    assert results["meta"]["agent"] == "stub" and results["meta"]["frozen"] is True
    assert set(results["packs"]["S1"]) >= {"paths", "chars", "recall", "confident"}
    assert all(run["diff_files"] == [] for run in results["runs"].values())  # the stub never writes
