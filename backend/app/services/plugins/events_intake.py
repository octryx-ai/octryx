"""Validate the active installation, signature and event schema before adding a trigger to the outbox."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from octryx_plugins.events import (
    ITEM_FIELDS,
    MAX_BODY_BYTES,
    TYPE_UNKNOWN,
    VERSION_UNSUPPORTED,
    PluginEventRefusedError,
    event_id,
    event_kind,
    event_version,
    parse_event_body,
    validate_event,
)
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import PluginInstall
from ...models.runtime.plugin_install import STATUS_ACTIVE
from .events_catalog import event_type
from .events_secret import SecretRevision, install_secret, secret_revision
from .events_signature import SIGNATURE_INVALID, signature_refusal


async def _install(db: AsyncSession, install_id: str) -> tuple[SecretRevision | None, str | None]:
    install = await db.get(PluginInstall, str(install_id or ""))
    if install is None or not install.workspace_id or install.status != STATUS_ACTIVE:
        return None, None
    revision = await secret_revision(db, install)
    return revision, await install_secret(db, install) if revision is not None else None


async def _still_active(db: AsyncSession, install_id: str, revision: SecretRevision) -> PluginInstall | None:
    # Read again under a shared lock held to the commit: a switch-off or upgrade waits for this event, or this event
    # sees it. Only after the signature: the secret's use is recorded on its own, and no unsigned caller locks.
    install = await db.get(PluginInstall, str(install_id), with_for_update={"read": True}, populate_existing=True)
    if install is None or not install.workspace_id or install.status != STATUS_ACTIVE:
        return None
    return install if await secret_revision(db, install, lock=True) == revision else None


def trigger_event(install: PluginInstall, body: dict[str, Any]) -> dict[str, Any]:
    triggers = dict(install.manifest_json or {}).get("contributes", {}).get("triggers") or []
    event = validate_event(triggers, body)
    return {
        "type": event_type(install.plugin_key, event.type), "source": f"plugin:{install.plugin_key}",
        # stored as naive UTC, like every other time in the outbox
        "occurred_at": event.occurred_at.replace(tzinfo=None), "workspace_id": install.workspace_id,
        "subject": {"kind": event.subject_kind, "id": event.subject_id},
        "dedupe_key": _dedupe_key(install, event.id), "data": event.data,
        "external": True, "verified": "hmac",
    }


def _dedupe_key(install: PluginInstall, sent_id: str) -> str:
    # No version in it: an event sent again after an upgrade or a rollback is still the same event.
    return f"plugin:{install.id}:{sent_id}"


async def _is_retry(db: AsyncSession, install: PluginInstall, body: dict[str, Any]) -> bool:
    from .events_outbox import already_taken

    try:
        kind, key, version = event_kind(body), _dedupe_key(install, event_id(body)), event_version(body)
    except PluginEventRefusedError:
        return False
    return await already_taken(db, workspace_id=install.workspace_id, type=event_type(install.plugin_key, kind),
                               dedupe_key=key, version=version)


async def accept(db: AsyncSession, install_id: str, headers: Mapping[str, str], raw: bytes) -> dict[str, Any]:
    revision, secret = await _install(db, install_id)
    # Unknown, switched off, platform-wide, without a secret or wrongly signed: one answer, so no caller learns which
    # installs exist. Only a request signed with the install's secret hears more (its timestamp, its body).
    refused = signature_refusal(secret, headers, raw) if secret else SIGNATURE_INVALID
    if refused and refused != SIGNATURE_INVALID:
        raise PluginEventRefusedError(401, refused, "The event's timestamp is outside the 5-minute window.")
    if refused or revision is None or (install := await _still_active(db, install_id, revision)) is None:
        raise PluginEventRefusedError(401, SIGNATURE_INVALID, "The event is not signed with this address's secret.")
    body = parse_event_body(raw)
    try:
        event = trigger_event(install, body)
    except PluginEventRefusedError as error:
        # What an earlier version of the plugin already took stays taken: its retry is a duplicate, not a refusal.
        if error.code in (TYPE_UNKNOWN, VERSION_UNSUPPORTED) and await _is_retry(db, install, body):
            return {"event_id": None, "duplicate": True}
        raise
    from .events_outbox import emit

    stored = await emit(db, event)
    return {"event_id": stored, "duplicate": stored is None}


__all__ = ["ITEM_FIELDS", "MAX_BODY_BYTES", "PluginEventRefusedError",
           "accept", "trigger_event"]
