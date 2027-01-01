"""Scan an isolated batch of repository files with the operator's Gitleaks binary."""

import json
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path


class SnapshotScanError(Exception):
    pass


def _stage(files: Path, candidates: Mapping[str, bytes]) -> dict[Path, str]:
    staged = {}
    for name, data in candidates.items():
        relative = Path(name)
        if not name or relative.is_absolute() or ".." in relative.parts or relative.as_posix() != name:
            raise SnapshotScanError
        target = files / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)
        staged[target] = name
    return staged


def scan_snapshot_secrets(binary: str, candidates: Mapping[str, bytes]) -> set[str]:
    if not candidates:
        return set()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            files = root / "files"
            staged = _stage(files, candidates)
            report = root / "report.json"
            result = subprocess.run(
                [binary, "dir", str(files), "--no-banner", "--redact=100", "--ignore-gitleaks-allow",
                 "--report-format=json", "--report-path", str(report)],
                cwd=root, env={}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=120, check=False,
            )
            findings = json.loads(report.read_bytes())
            if not isinstance(findings, list) or result.returncode != int(bool(findings)):
                raise SnapshotScanError
            return {staged[files / item["File"]] for item in findings}
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired):
        raise SnapshotScanError from None
