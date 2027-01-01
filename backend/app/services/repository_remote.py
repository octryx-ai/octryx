"""The repository a git remote names. A remote carrying credentials is refused, never cleaned."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .repository_hosts import RepositoryAddressError, RepositoryLocation, parse_repository_url

MAX_REMOTE_CHARS = 512
_SCP = re.compile(r"^[A-Za-z0-9._-]+@([A-Za-z0-9.-]+):([A-Za-z0-9._~/-]+)$")

REASON_REMOTE_MISSING = "repository_remote_missing"
REASON_REMOTE_INVALID = "repository_remote_invalid"
REASON_REMOTE_HAS_CREDENTIALS = "remote_url_has_credentials"


class RemoteRefusedError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _host_and_path(value: str) -> tuple[str, str]:
    scp = _SCP.match(value)
    if scp is not None:
        return scp.group(1), scp.group(2)
    parts = urlsplit(value)
    scheme = parts.scheme.lower()
    if scheme in {"http", "https"}:
        if parts.username is not None or parts.password is not None:
            raise RemoteRefusedError(REASON_REMOTE_HAS_CREDENTIALS)
    elif scheme == "ssh":
        # An ssh user name is no credential (``git@``, ``alice@``); a password is.
        if parts.password is not None:
            raise RemoteRefusedError(REASON_REMOTE_HAS_CREDENTIALS)
    else:
        raise RemoteRefusedError(REASON_REMOTE_INVALID)
    if parts.query or parts.fragment or not parts.hostname:
        raise RemoteRefusedError(REASON_REMOTE_INVALID)
    return parts.hostname, parts.path


def parse_remote(raw: object) -> RepositoryLocation:
    if raw is None or (type(raw) is str and not raw.strip()):
        raise RemoteRefusedError(REASON_REMOTE_MISSING)
    if type(raw) is not str or len(raw) > MAX_REMOTE_CHARS or any(ch.isspace() for ch in raw.strip()):
        raise RemoteRefusedError(REASON_REMOTE_INVALID)
    host, path = _host_and_path(raw.strip())
    path = path.strip("/")
    path = path[:-4] if path.endswith(".git") else path
    try:
        return parse_repository_url(f"https://{host.lower()}/{path}", known_host_only=False)
    except RepositoryAddressError:
        raise RemoteRefusedError(REASON_REMOTE_INVALID) from None


__all__ = [
    "REASON_REMOTE_HAS_CREDENTIALS",
    "REASON_REMOTE_INVALID",
    "REASON_REMOTE_MISSING",
    "RemoteRefusedError",
    "parse_remote",
]
