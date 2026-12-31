"""The operator backfill adds lineage from a local checkout, writes one new file and reports counts only."""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "backfill_git_lineage.py"
PATH = "db/a.sql"
OLD, NEW = b"select 1; -- private\n", b"create index i on t (c); -- private\n"

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="git is required")


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("backfill_git_lineage", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Checkout:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        date = "2024-01-02T12:00:00+0000"
        env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        env |= {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
        identity = ("-c", "user.name=Private Person", "-c", "user.email=private@example.invalid")
        done = subprocess.run(
            ["git", *identity, "-c", "commit.gpgsign=false", *args],
            cwd=self.root, env=env, check=True, capture_output=True,
        )
        return done.stdout.decode().strip()

    def commit(self, message, **files):
        for name, data in files.items():
            target = self.root / {"sql": PATH, "other": "private.txt"}[name]
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(data)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def merged(tmp_path):
    # A root, a direct change, and a merge that brings in a side change.
    repo = Checkout(tmp_path / "sample")
    repo.commit("DEMO-1 private", sql=b"select 0;\n", other=b"0")
    direct = repo.commit("DEMO-2 private", sql=OLD)
    repo.git("checkout", "-q", "-b", "side")
    side = repo.commit("DEMO-3 private", sql=NEW)
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "Merge #7 private", "side")
    head = repo.git("rev-parse", "HEAD")
    record = {"digest": hashlib.sha256(NEW).hexdigest(), "history": {"commits": [], "warnings": []}}
    index = tmp_path / f"history-{head}.json"
    index.write_text(json.dumps({"revision": head, "files": {PATH: record}}))
    return repo, index, {"head": head, "side": side, "direct": direct}


def run(script, repo, index, *extra):
    return script.main(["--repo", str(repo.root), "--history", str(index), *map(str, extra)])


def test_backfill_writes_verified_lineage_to_a_new_file(script, merged, tmp_path, capsys):
    repo, index, ids = merged
    before, output = index.read_bytes(), tmp_path / "new.json"
    assert run(script, repo, index, "--output", output) == 0
    result = json.loads(output.read_text())
    history = result["files"][PATH]["history"]
    shared = {"basis": "first_parent", "date": "2024-01-02"}
    head = ids["head"]
    assert result["revision"] == head and list(result["files"]) == [PATH]
    assert history["lineage"] == [
        {"commit": head, "references": ["#7", "DEMO-3"], "same_content": True, "checks": ["sql_index"], **shared},
        {"commit": ids["direct"], "references": ["DEMO-2"], "same_content": False, "checks": [], **shared},
    ]
    assert history["lineage_complete"] is True
    printed = capsys.readouterr().out
    report = json.loads(printed)
    assert (report["rows"], report["rows_same_content"], report["commits_examined"]) == (2, 1, 3)
    assert report["checks"] == {"sql_index": 1} and report["complete"] and report["written"]
    assert "private" not in output.read_text().lower() and PATH not in printed and "DEMO" not in printed
    assert index.read_bytes() == before and repo.git("status", "--porcelain") == ""


def test_report_only_writes_nothing(script, merged, tmp_path, capsys):
    repo, index, _ = merged
    files = sorted(tmp_path.iterdir())
    assert run(script, repo, index) == 0
    assert json.loads(capsys.readouterr().out)["written"] is False
    assert sorted(tmp_path.iterdir()) == files


def test_depth_is_a_reported_bound(script, merged, capsys):
    repo, index, _ = merged
    assert run(script, repo, index, "--depth", 1) == 0
    report = json.loads(capsys.readouterr().out)
    assert (report["rows"], report["complete"]) == (1, False)


def test_another_head_is_refused(script, merged, tmp_path, capsys):
    repo, index, _ = merged
    repo.commit("later", other=b"1")
    output = tmp_path / "new.json"
    assert run(script, repo, index, "--output", output) == 2
    assert "HEAD" in capsys.readouterr().err and not output.exists()


def test_a_changed_digest_gets_no_lineage(script, merged, capsys):
    repo, index, _ = merged
    data = json.loads(index.read_text())
    data["files"][PATH]["digest"] = "0" * 64
    index.write_text(json.dumps(data))
    assert run(script, repo, index) == 0
    report = json.loads(capsys.readouterr().out)
    assert (report["files_matching"], report["rows"]) == (0, 0)


def test_output_never_replaces_a_file_or_enters_the_checkout(script, merged):
    repo, index, _ = merged
    before = index.read_bytes()
    for output in (index, repo.root / "new.json", repo.root / ".git" / "new.json"):
        assert run(script, repo, index, "--output", output) == 2
    assert index.read_bytes() == before
    assert not (repo.root / "new.json").exists() and not (repo.root / ".git" / "new.json").exists()
