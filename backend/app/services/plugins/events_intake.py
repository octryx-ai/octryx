"""One plugin event in: the install named in the address (active in its Workspace, with an event secret), the
signature, a type the plugin's manifest declares, then one trigger event into the Workspace's outbox."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import PluginInstall
from ...models.runtime.plugin_install import STATUS_ACTIVE
from ..flows.trigger_outbox import ITEM_FIELDS as OUTBOX_ITEM_FIELDS
from ..flows.trigger_outbox import MAX_DATA_BYTES
from .events_catalog import event_type
from .events_secret import install_secret
from .events_signature import SIGNATURE_INVALID, signature_refusal
from .manifest_triggers import RESERVED_DATA_KEYS

MAX_BODY_BYTES = 64 * 1024
MAX_TEXT = 1000
MAX_ID = 200
FUTURE_SKEW = timedelta(minutes=5)
ITEM_FIELDS = tuple(name for name in OUTBOX_ITEM_FIELDS if name not in RESERVED_DATA_KEYS)


class PluginEventRefusedError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message

    def detail(self) -> dict[str, str]:
        return {"state": "denied", "code": self.code, "message": self.message}


def _invalid(message: str) -> PluginEventRefusedError:
    return PluginEventRefusedError(422, "event_invalid", message)


async def _install(db: AsyncSession, install_id: str) -> tuple[PluginInstall | None, str | None]:
    install = await db.get(PluginInstall, str(install_id or ""))
    if install is None or not install.workspace_id or install.status != STATUS_ACTIVE:
        return None, None
    return install, await install_secret(db, install)


def _text(value: Any, name: str, limit: int = MAX_ID) -> str:
    text = str(value if isinstance(value, str | int) and not isinstance(value, bool) else "").strip()
    if not text:
        raise _invalid(f"'{name}' is a non-empty string.")
    return text[:limit]


def _occurred_at(value: Any) -> datetime:
    try:
        moment = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        raise _invalid("'occurred_at' is an ISO 8601 time with its offset.") from None
    if moment.tzinfo is None:
        raise _invalid("'occurred_at' names its offset (for example Z).")
    moment = moment.astimezone(UTC)
    if moment > datetime.now(UTC) + FUTURE_SKEW:
        raise _invalid("'occurred_at' is in the future.")
    return moment.replace(tzinfo=None)  # stored as naive UTC, like every other time in the outbox


def _data(raw: Any, declared: list[str]) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise _invalid("'data' is an object.")
    allowed = set(ITEM_FIELDS) | set(declared)
    data = {key: (value[:MAX_TEXT] if isinstance(value, str) else value) for key, value in raw.items()
            if key in allowed and (value is None or isinstance(value, str | int | float | bool))}
    if len(json.dumps(data, default=str).encode()) > MAX_DATA_BYTES:
        raise _invalid(f"'data' is at most {MAX_DATA_BYTES} bytes.")
    return data


def trigger_event(install: PluginInstall, body: dict[str, Any]) -> dict[str, Any]:
    kind = _text(body.get("type"), "type", 40)
    trigger = next((item for item in dict(install.manifest_json or {}).get("contributes", {}).get("triggers") or []
                    if item.get("type") == kind), None)
    if trigger is None:
        raise PluginEventRefusedError(422, "trigger_type_unknown",
                                      f"The plugin's manifest declares no trigger '{kind}'.")
    event_id = _text(body.get("id"), "id")
    subject = body.get("subject") if isinstance(body.get("subject"), dict) else {}
    return {
        "type": event_type(install.plugin_key, kind), "source": f"plugin:{install.plugin_key}",
        "occurred_at": _occurred_at(body.get("occurred_at")), "workspace_id": install.workspace_id,
        "subject": {"kind": trigger["subject_kind"], "id": _text(subject.get("id"), "subject.id")},
        "dedupe_key": f"plugin:{install.id}:{event_id}", "data": _data(body.get("data"), trigger.get("fields") or []),
        "external": True, "verified": "hmac",
    }


def _no_constant(name: str) -> Any:
    raise ValueError(f"{name} is not JSON")


def _body(raw: bytes) -> dict[str, Any]:
    try:
        body = json.loads(raw or b"{}", parse_constant=_no_constant)
    except ValueError:
        raise _invalid("The body is a JSON object.") from None
    if not isinstance(body, dict):
        raise _invalid("The body is a JSON object.")
    return body


async def accept(db: AsyncSession, install_id: str, headers: Mapping[str, str], raw: bytes) -> dict[str, Any]:
    install, secret = await _install(db, install_id)
    # Unknown, switched off, platform-wide, without a secret or wrongly signed: one answer, so no caller learns which
    # installs exist. Only a request signed with the install's secret hears more (its timestamp, its body).
    refused = signature_refusal(secret, headers, raw) if install is not None and secret else SIGNATURE_INVALID
    if refused == SIGNATURE_INVALID:
        raise PluginEventRefusedError(401, SIGNATURE_INVALID, "The event is not signed with this address's secret.")
    if refused:
        raise PluginEventRefusedError(401, refused, "The event's timestamp is outside the 5-minute window.")
    event = trigger_event(install, _body(raw))
    from .events_outbox import emit

    stored = await emit(db, event)
    return {"event_id": stored, "duplicate": stored is None}


__all__ = ["ITEM_FIELDS", "MAX_BODY_BYTES", "PluginEventRefusedError",
           "accept", "trigger_event"]
