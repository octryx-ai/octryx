"""Derive a project only from an issue identifier."""

import re

_KEY = re.compile(r"^([A-Z][A-Z0-9_]*)-\d+$")


def container(external_id: str | None, scope: object) -> str | None:
    match = _KEY.match((external_id or "").strip())
    return match.group(1) if match else None
