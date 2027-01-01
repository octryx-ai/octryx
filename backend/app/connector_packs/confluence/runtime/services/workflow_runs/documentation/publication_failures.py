"""Which publish & prove failure class a Cloud v2 error belongs to."""

from __future__ import annotations

from ..platform.dispatch import CLASS_EXTERNAL, CLASS_PERMISSION
from .confluence_v2_errors import (
    KIND_CONFLICT,
    KIND_MALFORMED,
    KIND_NOT_FOUND,
    KIND_PERMISSION,
    KIND_REJECTED,
    KIND_TRANSPORT,
    KIND_UNAVAILABLE,
    V2Error,
)
from .failure_routes import PAGE_CHANGED, PROVIDER_UNAVAILABLE, PUBLISH_UNVERIFIED, TARGET_DRIFT


def class_of_v2_error(error: V2Error, *, before_send: bool) -> str:
    # A send that may have applied is never classified here: it goes to reconciliation.
    if error.kind == KIND_CONFLICT:
        return PAGE_CHANGED  # HTTP 409, by status code only
    if error.kind == KIND_PERMISSION:
        return CLASS_PERMISSION
    if error.kind == KIND_NOT_FOUND:
        return TARGET_DRIFT
    if error.kind == KIND_REJECTED:
        return CLASS_EXTERNAL
    if error.kind in (KIND_UNAVAILABLE, KIND_TRANSPORT):
        return PROVIDER_UNAVAILABLE if before_send else PUBLISH_UNVERIFIED
    if error.kind == KIND_MALFORMED:
        return TARGET_DRIFT if before_send else PUBLISH_UNVERIFIED
    return PUBLISH_UNVERIFIED


__all__ = ["class_of_v2_error"]
