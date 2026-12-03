from __future__ import annotations

import shutil
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "codemap"
FASTAPI_APP = FIXTURES / "fastapi_app"
EXPECTED = FIXTURES / "fastapi_app.expected.json"


def fixture_copy(tmp_path: Path) -> Path:
    target = tmp_path / "fastapi_app"
    shutil.copytree(FASTAPI_APP, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return target


def write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def by_id(records: list[dict], key: str = "id") -> dict[str, dict]:
    return {record[key]: record for record in records}


def calls_from(code_map: dict, caller: str) -> list[dict]:
    return [call for call in code_map["calls"] if call["caller"] == caller]


def route(code_map: dict, method: str, path: str) -> dict:
    return next(item for item in code_map["routes"] if item["method"] == method and item["path"] == path)


def auth(record: dict) -> list[tuple[str, str]]:
    return [(entry["via"], entry.get("symbol") or f"unknown:{entry['unknown']}") for entry in record["auth"]]
