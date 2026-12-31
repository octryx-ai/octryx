"""Whether an inbound model call that ends now may already have been charged."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx

from ..upstream_retry import UNSENT_TRANSPORT_ERRORS, possibly_charged_status


@dataclass(slots=True)
class ChargeState:
    possible: bool = False
    request_id: str = ""

    def begin(self) -> None:
        # A transport that reports no progress leaves a cancelled request unclear, so it counts as sent.
        self.possible, self.request_id = True, ""

    # httpcore's ``trace`` request extension: the only sign of whether a cancelled request had left. A proxy's
    # CONNECT carries nothing of the model call.
    async def trace(self, event: str, info: Mapping[str, Any]) -> None:
        if not event.endswith(".started"):
            return
        if ".connect_" in event:
            self.possible = False
        elif event.endswith(".send_request_headers.started") and info["request"].method != b"CONNECT":
            self.possible = True

    def failed(self, exc: httpx.TransportError) -> None:
        self.possible = not isinstance(exc, UNSENT_TRANSPORT_ERRORS)

    def answered(self, response: httpx.Response) -> None:
        self.possible = possibly_charged_status(response.status_code)
        self.request_id = response.headers.get("request-id", "")


__all__ = ["ChargeState"]
