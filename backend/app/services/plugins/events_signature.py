"""The request signature of a plugin event: the scheme of Octryx's own signed callbacks, checked the other way."""

from __future__ import annotations

import hmac
import re
import time
from collections.abc import Mapping

from ..inbound_alerts.signature import TIMESTAMP_TOLERANCE_SECONDS, sign_timestamped

TIMESTAMP_HEADER = "x-octryx-timestamp"
SIGNATURE_HEADER = "x-octryx-signature"
_TIMESTAMP = re.compile(r"[0-9]{1,12}")
SIGNATURE_INVALID = "signature_invalid"
TIMESTAMP_OUTSIDE_WINDOW = "timestamp_outside_window"


def signature_refusal(secret: str, headers: Mapping[str, str], body: bytes, *, now: float | None = None) -> str | None:
    timestamp = str(headers.get(TIMESTAMP_HEADER) or "").strip()
    signature = str(headers.get(SIGNATURE_HEADER) or "").strip()
    if not _TIMESTAMP.fullmatch(timestamp) or not signature:
        return SIGNATURE_INVALID
    # Bytes, so a non-ASCII header is simply unequal instead of raising inside compare_digest.
    expected = sign_timestamped(secret, timestamp, body).encode()
    if not hmac.compare_digest(expected, signature.encode("utf-8", "surrogatepass")):
        return SIGNATURE_INVALID
    if abs((time.time() if now is None else now) - int(timestamp)) > TIMESTAMP_TOLERANCE_SECONDS:
        return TIMESTAMP_OUTSIDE_WINDOW
    return None


__all__ = ["SIGNATURE_HEADER", "SIGNATURE_INVALID", "TIMESTAMP_HEADER", "TIMESTAMP_OUTSIDE_WINDOW",
           "signature_refusal"]
