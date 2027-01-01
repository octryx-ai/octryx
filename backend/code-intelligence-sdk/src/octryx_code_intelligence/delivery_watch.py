"""One bounded collection per invocation. Schedule with a non-overlapping operator CronJob."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from .delivery_cluster import collect_cluster

__all__ = ["MAX_FILE", "MAX_HISTORY", "read_history", "refresh"]

MAX_HISTORY = 24
MAX_FILE = 128_000


def read_history(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("rb") as source:
        raw = source.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ValueError("Oversized observation history")
    records = json.loads(raw)
    if not isinstance(records, list) or len(records) > MAX_HISTORY or not all(isinstance(r, dict) for r in records):
        raise ValueError("Invalid observation history")
    return records


def refresh(config: dict, path: Path) -> None:
    facts = collect_cluster(config)
    previous = read_history(path)
    if previous and facts["observed_at"] <= previous[-1]["observed_at"]:
        raise ValueError("Observation did not advance")
    raw = json.dumps([*previous[-(MAX_HISTORY - 1):], facts]).encode()
    if len(raw) > MAX_FILE:
        raise ValueError("Snapshot exceeds the watch limit")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        try:
            os.fchmod(file.fileno(), 0o640)
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
            os.replace(file.name, path)
        finally:
            Path(file.name).unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        refresh(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]))
    except Exception:
        sys.exit("Observation failed. Previous evidence retained.")
    print("Observation recorded.")
