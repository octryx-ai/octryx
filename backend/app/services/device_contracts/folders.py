"""Canonical device folder and allowlist comparison shared by dispatch and gateway checks."""

import posixpath
from typing import Any


def normalized_folder(value: Any) -> str:
    text = str(value or "") if isinstance(value, str) else ""
    if not text.startswith("/") or "\x00" in text or ".." in text.split("/") or len(text) > 500:
        return ""
    return posixpath.normpath(text)


def folder_allowlisted(folder: str, allowlist: list[str]) -> bool:
    for allowed in allowlist:
        root = posixpath.normpath(str(allowed))
        if folder == root or folder.startswith(root.rstrip("/") + "/"):
            return True
    return False
