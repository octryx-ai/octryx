import json
import subprocess
from pathlib import Path

import pytest

from app.services.knowledge.sources.sync.contract import ConnectorError
from app.services.knowledge.sources.sync.git_rest_scan import scan
from app.services.knowledge.sources.sync.git_snapshot import OUTCOME_EXCLUDED, SnapshotEntry


def scanner(monkeypatch, code, report):
    def execute(args, **options):
        assert args[:2] == ["scanner", "dir"]
        assert "--redact=100" in args and "--ignore-gitleaks-allow" in args
        assert options["env"] == {} and options["timeout"] == 120
        directory = Path(args[2])
        assert sorted(p.name for p in directory.rglob("*.md")) == ["guide.md", "notes.md"]
        Path(args[-1]).write_text(json.dumps(report))
        return subprocess.CompletedProcess(args, code)

    monkeypatch.setattr(subprocess, "run", execute)


def entries():
    return [SnapshotEntry("docs/guide.md", None, b"public"), SnapshotEntry("notes.md", None, b"sample"),
            SnapshotEntry("secret.md", None, b"restricted"), SnapshotEntry("other", "skipped")]


def test_excludes_only_findings_and_sensitive_paths(monkeypatch):
    scanner(monkeypatch, 1, [{"File": "docs/guide.md"}])
    marked, readable, sensitive, skipped = scan("scanner", entries())
    assert marked.skip == sensitive.skip == OUTCOME_EXCLUDED
    assert marked.data is sensitive.data is None
    assert readable.data == b"sample" and skipped.skip == "skipped"


@pytest.mark.parametrize(("code", "report"), [(0, [{"File": "notes.md"}]), (1, []), (2, []),
                                              (1, [{"File": "unknown"}]), (0, {})])
def test_inconsistent_scan_aborts_the_snapshot(monkeypatch, code, report):
    scanner(monkeypatch, code, report)
    with pytest.raises(ConnectorError):
        scan("scanner", entries())


def test_refuses_paths_outside_the_staging_directory(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: pytest.fail("scanner started"))
    with pytest.raises(ConnectorError):
        scan("scanner", [SnapshotEntry("../outside.md", None, b"sample")])
