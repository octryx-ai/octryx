"""Results of connector connection tests: the shared result shape plus the outcomes only connectors have."""

from __future__ import annotations

from typing import Any

from ..connection_test_errors import exception_failure
from ..connection_test_result import (
    CONNECTION_TEST_FAILURE_REASONS,
    REASON_COMMAND_FAILED,
    REASON_EGRESS_REFUSED,
    REASON_HTTP_STATUS,
    REASON_TIMEOUT,
    REASON_TRANSPORT,
    REASON_UNEXPECTED,
    RERUN_HINT,
    closed_count,
    connection_failure,
    connection_success,
    runtime_facts,
    strict_version,
)


def http_status_failure(service: str, status_code: int) -> dict[str, Any]:
    status = int(status_code)
    return connection_failure(f"{service} returned HTTP {status}.", reason=REASON_HTTP_STATUS, http_status=status)


def command_failure(service: str, exit_code: int) -> dict[str, Any]:
    code = int(exit_code)
    return connection_failure(f"{service} probe command failed.", reason=REASON_COMMAND_FAILED, exit_code=code)


__all__ = [
    "CONNECTION_TEST_FAILURE_REASONS",
    "REASON_COMMAND_FAILED",
    "REASON_EGRESS_REFUSED",
    "REASON_HTTP_STATUS",
    "REASON_TIMEOUT",
    "REASON_TRANSPORT",
    "REASON_UNEXPECTED",
    "RERUN_HINT",
    "closed_count",
    "command_failure",
    "connection_success",
    "exception_failure",
    "http_status_failure",
    "runtime_facts",
    "strict_version",
]
