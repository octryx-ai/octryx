"""A new mail as a signed plugin event to Octryx: POST /api/v1/plugin-events/<install>, HMAC over timestamp and
body."""

from __future__ import annotations

import hashlib
import hmac
import json
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable

from .config import Config
from .items import sender_domain

EVENT_TYPE = "mail.received"
Send = Callable[[urllib.request.Request], int]


RETRIED = frozenset({401, 404, 408, 429})


class PushRefusedError(RuntimeError):
    def __init__(self, status: int) -> None:
        super().__init__(f"Octryx answered {status}")
        self.status = status

    @property
    def permanent(self) -> bool:
        # Octryx refuses this mail itself (a 4xx about the event): sending it again can never succeed.
        return 400 <= self.status < 500 and self.status not in RETRIED


def signature(secret: str, stamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), stamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def _send(request: urllib.request.Request) -> int:
    try:
        with urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context()) as answer:
            return answer.status
    except urllib.error.HTTPError as refused:
        return refused.code


def event(item: dict, *, mailbox: str, sender: str) -> dict:
    data = {key: item[key] for key in ("title", "kind", "status", "customer", "created_at", "link") if item.get(key)}
    return {"id": item["id"], "type": EVENT_TYPE, "occurred_at": item["created_at"], "subject": {"id": item["id"]},
            "data": {**data, "mailbox": mailbox, "sender_domain": sender_domain(sender) or None}}


def push(config: Config, body: dict, *, send: Send = _send, now: Callable[[], float] = time.time) -> None:
    raw = json.dumps(body, separators=(",", ":")).encode()
    stamp = str(int(now()))
    request = urllib.request.Request(
        f"{config.octryx_url}/api/v1/plugin-events/{config.install_id}", data=raw, method="POST",
        headers={"Content-Type": "application/json", "X-Octryx-Timestamp": stamp,
                 "X-Octryx-Signature": signature(config.event_secret, stamp, raw)})
    status = send(request)
    # 202: taken (a replay answers 202 as a duplicate). Anything else is the bridge's to retry or report.
    if status != 202:
        raise PushRefusedError(status)


__all__ = ["EVENT_TYPE", "PushRefusedError", "event", "push", "signature"]
