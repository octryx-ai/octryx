"""Refusals of a Work source, whichever adapter raises them."""

from __future__ import annotations

from importlib.util import find_spec

from fastapi import HTTPException

from ....exceptions.intake import IntakeSourceError

CODE_CONNECTION_UNAVAILABLE = "intake_connection_unavailable"
CONNECTION_REFUSAL_CODES = ("connection_disabled", "connection_not_available", "connection_use_disabled",
                            "connection_ambiguous", "scope_not_allowed")
_CONFIGURATION_CODES = {CODE_CONNECTION_UNAVAILABLE, *CONNECTION_REFUSAL_CODES}


def register_configuration_codes(*codes: str) -> None:
    # An adapter names its own codes that an admin settles by configuration (409, not 502).
    _CONFIGURATION_CODES.update(codes)


def source_error(error: IntakeSourceError) -> HTTPException:
    status = 409 if error.refusal or error.code in _CONFIGURATION_CODES else 502
    return HTTPException(status_code=status, detail={"state": "failed", "code": error.code, "message": str(error)})


def adapter_installed(package: str) -> bool:
    # A directory left behind with only ``__pycache__`` still has a spec, but no ``__init__`` as its origin.
    spec = find_spec(package)
    return spec is not None and spec.origin is not None


__all__ = ["CODE_CONNECTION_UNAVAILABLE", "CONNECTION_REFUSAL_CODES", "IntakeSourceError", "adapter_installed",
           "register_configuration_codes", "source_error"]
