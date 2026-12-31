"""Stable document identity shared by repository snapshots and sync."""

import hashlib


def external_id_of(path: str) -> str:
    return hashlib.sha256(path.encode("utf-8")).hexdigest()[:40]
