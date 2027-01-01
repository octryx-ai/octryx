"""Optional operator-managed secret scan before a REST snapshot becomes visible."""

import re

from octryx_code_intelligence.protected_structure import structure_count

from ....content_security.snapshot_secrets import SnapshotScanError, scan_snapshot_secrets
from .contract import REASON_SOURCE_UNAVAILABLE, ConnectorError
from .git_snapshot import OUTCOME_EXCLUDED, SnapshotEntry

_SENSITIVE_PATH = re.compile(
    r"secret|passwd|password|token|credential|users?[-.]|/cert/|keystore|truststore|private.key|"
    r"\.env|\.p12|\.jks|\.pem|\.key|\.base64|kubeconfig|auth[-_.]", re.I,
)
_SENSITIVE_CONTENT = re.compile(
    rb"BEGIN [^\n]*PRIVATE KEY|(?:password|passwd|access_key|client_secret|api_key|secret_key|authorization)"
    rb"\s*[\"']?\s*[:=]\s*\S+", re.I,
)


def scan(binary: str, entries: list[SnapshotEntry]) -> tuple[SnapshotEntry, ...]:
    blocked = set()
    candidates = {}
    for entry in entries:
        if entry.skip is not None:
            continue
        if _SENSITIVE_PATH.search(entry.path) or _SENSITIVE_CONTENT.search(entry.data or b""):
            blocked.add(entry.path)
        else:
            candidates[entry.path] = entry.data or b""
    try:
        blocked.update(scan_snapshot_secrets(binary, candidates))
    except SnapshotScanError:
        raise ConnectorError(REASON_SOURCE_UNAVAILABLE) from None
    return tuple(_excluded(e) if e.path in blocked else e for e in entries)


def _excluded(entry: SnapshotEntry) -> SnapshotEntry:
    # Drop the content. A file blocked only for its content keeps the number of its configured values.
    count = None if _SENSITIVE_PATH.search(entry.path) else structure_count(entry.path, entry.data)
    return SnapshotEntry(entry.path, OUTCOME_EXCLUDED, structure_count=count)
