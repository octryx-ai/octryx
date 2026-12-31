"""The ``/api/v1`` answer to a refused turn: the shared status and a closed ``code`` a client can branch on."""

from __future__ import annotations

from fastapi import HTTPException

from ..session_contracts.turn_refusals import TurnRefusal


def api_refusal_http_exception(refusal: TurnRefusal) -> HTTPException:
    return HTTPException(
        status_code=refusal.http_status, detail={"code": refusal.state.value, "detail": refusal.detail}
    )


__all__ = ["api_refusal_http_exception"]
