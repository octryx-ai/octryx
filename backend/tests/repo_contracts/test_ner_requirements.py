"""The named-entity closure outside the lock: hash-pinned, the two models included, nothing the lock already has."""

from __future__ import annotations

import re
import tomllib

from tests.guards._support import REPO_ROOT

REQUIREMENTS = REPO_ROOT / "docker" / "ner" / "requirements.txt"
_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:==|@)")


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _entries() -> dict[str, str]:
    entries: dict[str, str] = {}
    current = ""
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        match = _NAME.match(line)
        if match:
            current = _canonical(match.group(1))
            entries[current] = line
        elif current and line.strip():
            entries[current] += "\n" + line
    return entries


def _locked() -> set[str]:
    lock = tomllib.loads((REPO_ROOT / "backend" / "uv.lock").read_text(encoding="utf-8"))
    return {_canonical(package["name"]) for package in lock["package"]}


def test_every_requirement_is_pinned_by_digest():
    entries = _entries()
    assert entries
    for name, entry in entries.items():
        assert "--hash=sha256:" in entry, name
        assert "==" in entry.splitlines()[0] or "@ https://" in entry.splitlines()[0], name


def test_presidio_and_both_models_are_in_and_nothing_the_lock_has_is():
    entries = _entries()
    assert {"presidio-analyzer", "spacy", "de-core-news-md", "en-core-web-md"} <= set(entries)
    assert "presidio-analyzer==2.2.366" in entries["presidio-analyzer"]
    assert not set(entries) & _locked(), "a locked package installed twice would shadow nothing but drift silently"
