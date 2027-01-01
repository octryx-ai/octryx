"""The base error of Knowledge retrieval and the refusals of a Workspace identity. Constructors take no message."""

from __future__ import annotations

from enum import StrEnum


class RetrievalFailureState(StrEnum):
    DENIED = "denied"
    INVALID_REQUEST = "invalid_request"
    NEEDS_CONFIGURATION = "needs_configuration"
    UNAVAILABLE = "unavailable"
    STORE_CONTRACT_VIOLATION = "store_contract_violation"


class KnowledgeRetrievalError(Exception):
    state: RetrievalFailureState = RetrievalFailureState.DENIED
    default_message = "knowledge retrieval failed"

    def __init__(self) -> None:
        super().__init__(self.default_message)


class WorkspaceScopeError(KnowledgeRetrievalError):
    # Retrieval is denied, never widened.
    state = RetrievalFailureState.DENIED
    default_message = "a valid workspace is required"


class WorkspaceRequiredError(WorkspaceScopeError):
    default_message = "workspace is required"


class InvalidWorkspaceError(WorkspaceScopeError):
    default_message = "workspace must be a canonical non-nil UUID"
