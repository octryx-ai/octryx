"""The error a Bitbucket Cloud call ends with; status 0 is a connection that cannot make the call."""

from __future__ import annotations


class CloudApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


__all__ = ["CloudApiError"]
