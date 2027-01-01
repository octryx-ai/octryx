"""The states and base errors of a refused evidence request, shared by the Knowledge ledger and the database clock.
Constructors take no free text, so nothing internal reaches a payload or a log."""

from __future__ import annotations

from enum import StrEnum


class EvidenceLedgerState(StrEnum):
    OK = "ok"
    DENIED = "denied"
    NOT_FOUND = "not_found"
    INVALID_REQUEST = "invalid_request"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    NEEDS_CONFIGURATION = "needs_configuration"
    # An empty Workspace is not a misconfiguration: no source yet, or sources whose projection is pending.
    NO_SOURCES = "no_sources"
    PROJECTION_PENDING = "projection_pending"
    UNAVAILABLE = "unavailable"
    CONTRACT_VIOLATION = "contract_violation"
    LIMIT_EXCEEDED = "limit_exceeded"


class EvidenceLedgerError(Exception):
    state: EvidenceLedgerState = EvidenceLedgerState.CONTRACT_VIOLATION
    default_message = "knowledge evidence request failed"

    def __init__(self) -> None:
        super().__init__(self.default_message)


class EvidenceLedgerContractError(EvidenceLedgerError):
    state = EvidenceLedgerState.CONTRACT_VIOLATION
    default_message = "knowledge evidence dependency violated its contract"


__all__ = ["EvidenceLedgerContractError", "EvidenceLedgerError", "EvidenceLedgerState"]
