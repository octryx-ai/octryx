"""Classify failures shared by managed database and connector probes before sanitizing their output."""

from __future__ import annotations

from typing import Any

from . import connection_test_result as shared
from .connection_test_result import REASON_EGRESS_REFUSED
from .outbound_egress import EgressRefusedError


def exception_failure(service: str, exc: BaseException) -> dict[str, Any]:
    # An egress refusal is also a transport error: name it before the shared classification does.
    reason = REASON_EGRESS_REFUSED if isinstance(exc, EgressRefusedError) else None
    return shared.exception_failure(service, exc, reason=reason)


__all__ = ["exception_failure"]
