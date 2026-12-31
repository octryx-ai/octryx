"""Refusals of a connector's scope fields, raised by the provider that validates them and answered by the routes. They
stay importable when no provider is installed."""

from __future__ import annotations

from ...ledger.errors import InvalidEvidenceRequestError


class InvalidRestSourceError(ValueError):
    def __init__(self, code: str, field: str) -> None:
        super().__init__(code)
        self.code = code
        self.field = field


class InvalidPageTreeError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
        self.field = "page_trees"


class InvalidReleaseConfigError(InvalidEvidenceRequestError):
    def __init__(self, field: str, code: str) -> None:
        super().__init__()
        self.field = field
        self.code = code


__all__ = ["InvalidPageTreeError", "InvalidReleaseConfigError", "InvalidRestSourceError"]
