"""Sign the exact bytes sent to an Octryx plugin event endpoint."""

import hmac
import json
import time
from typing import Any

from .events import parse_event_body, validate_event
from .manifest import Manifest

SIGNATURE_HEADER = "x-octryx-signature"
TIMESTAMP_HEADER = "x-octryx-timestamp"


def event_headers(body: bytes, *, secret: str, timestamp: int | None = None) -> dict[str, str]:
    """Use a fresh signature on retries and keep the event ID unchanged."""
    if not isinstance(body, bytes):
        raise TypeError("Sign the encoded request body.")
    if not isinstance(secret, str) or not secret.strip():
        raise ValueError("An event secret is required.")
    stamp = int(time.time()) if timestamp is None else timestamp
    if type(stamp) is not int or not 0 <= stamp < 10**12:
        raise ValueError("Expected a Unix timestamp in seconds.")
    message = str(stamp).encode("ascii") + b"." + body
    digest = hmac.digest(secret.encode("utf-8"), message, "sha256")
    return {"content-type": "application/json", TIMESTAMP_HEADER: str(stamp),
            SIGNATURE_HEADER: "sha256=" + digest.hex()}


def prepare_event(manifest: Manifest, event: dict[str, Any], *, secret: str) -> tuple[bytes, dict[str, str]]:
    """Validate the wire representation before signing. Send the bytes without serializing again."""
    body = json.dumps(event, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    validate_event(manifest.triggers, parse_event_body(body))
    return body, event_headers(body, secret=secret)


__all__ = ["SIGNATURE_HEADER", "TIMESTAMP_HEADER", "event_headers", "prepare_event"]
