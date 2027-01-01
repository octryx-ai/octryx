"""The loopback stubs a connection type may reach under the running settings."""

from __future__ import annotations

from ...config import get_settings
from ...loopback_stub_policy import LOOPBACK_STUB_CONNECTIONS, effective_loopback_allowlist


def loopback_stub_exemption(connection: str) -> frozenset[str]:
    if connection not in LOOPBACK_STUB_CONNECTIONS:
        return frozenset()
    return effective_loopback_allowlist(get_settings())


__all__ = ["loopback_stub_exemption"]
