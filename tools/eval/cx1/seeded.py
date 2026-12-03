"""The seeded review cases (seeded/cases.json): `verify` checks every edit against its commit without a checkout,
`apply` puts one case into a worktree for the review map measurement."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES = HERE / "seeded" / "cases.json"
USAGE = "usage: seeded.py verify | seeded.py apply <case-id> <worktree>"


def repo_root() -> Path:
    return Path(subprocess.run(["git", "-C", str(HERE), "rev-parse", "--show-toplevel"], capture_output=True,
                               text=True, check=True).stdout.strip())


def load() -> dict:
    return json.loads(CASES.read_text(encoding="utf-8"))


def _show(root: Path, commit: str, path: str) -> str:
    return subprocess.run(["git", "-C", str(root), "show", f"{commit}:{path}"], capture_output=True, text=True,
                          check=True).stdout


# Each edited file's text at the case's commit with its edits applied; an `old` not there exactly once is an error.
def edited_files(root: Path, case: dict) -> dict[str, str]:
    files: dict[str, str] = {}
    for edit in case["edits"]:
        text = files.get(edit["path"]) or _show(root, case["commit"], edit["path"])
        count = text.count(edit["old"])
        if count != 1:
            raise ValueError(f"{case['id']}: {edit['path']}: `old` occurs {count} times at {case['commit'][:10]}")
        files[edit["path"]] = text.replace(edit["old"], edit["new"])
    return files


def problems(root: Path, cases: dict) -> list[str]:
    found: list[str] = []
    for case in cases["defects"]:
        try:
            for path, text in edited_files(root, case).items():
                if path.endswith(".py"):
                    compile(text, path, "exec")
        except (ValueError, SyntaxError, subprocess.CalledProcessError) as error:
            found.append(f"{case['id']}: {error}")
    for case in [*cases["defects"], *cases["clean"]]:
        parent = subprocess.run(["git", "-C", str(root), "rev-parse", case["base"]], capture_output=True, text=True)
        if parent.returncode != 0:
            found.append(f"{case['id']}: base {case['base']} is not in this clone")
    return found


def apply(root: Path, case_id: str, worktree: Path) -> None:
    cases = load()
    case = next((item for item in [*cases["defects"], *cases["clean"]] if item["id"] == case_id), None)
    if case is None:
        raise SystemExit(f"no case {case_id}")
    subprocess.run(["git", "-C", str(worktree), "checkout", "-q", "--detach", case["commit"]], check=True)
    for path, text in (edited_files(root, case) if case.get("edits") else {}).items():
        (worktree / path).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["verify"]:
        issues = problems(repo_root(), load())
        print("\n".join(issues) or "all seeded cases apply")
        raise SystemExit(1 if issues else 0)
    if sys.argv[1:2] == ["apply"] and len(sys.argv) == 4:
        apply(repo_root(), sys.argv[2], Path(sys.argv[3]).resolve())
        raise SystemExit(0)
    raise SystemExit(USAGE)
