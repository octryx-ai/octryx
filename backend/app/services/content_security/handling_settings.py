"""A Workspace's content handling as its admins see and change it (GET/PUT .../content-handling)."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, WorkspaceContentGovernance, WorkspaceContentHandling
from ...time_utils import utc_now
from ..content_handling.plan import (
    ACTIONS,
    AUDIT_ACTION,
    AUDIT_RESOURCE,
    KINDS,
    REROUTING,
    SHIPPED_DEFAULTS,
    SURFACE_GATEWAY,
    SURFACE_PLATFORM,
    ContentKind,
)
from ..content_handling.store import governance_alias, workspace_settings
from ..policy_evaluation.runtime import alias_approvals
from .handling_preview import fixed_outcomes, reroute_masked_at, reroute_unavailable, surface_actions
from .ner_settings import ner_view, require_languages

ACTION_DEFAULT = "default"
GOVERNANCE_ALIAS = "governance_alias"
CODE_KIND_UNKNOWN = "content_handling_kind_unknown"
CODE_ACTION_INVALID = "content_handling_action_invalid"
CODE_ALIAS_REQUIRED = "content_handling_alias_required"
CODE_ALIAS_UNKNOWN = "content_handling_alias_unknown"
CODE_ALIAS_IN_USE = "content_handling_alias_in_use"
CODE_CONFLICT = "content_handling_conflict"


def _invalid(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"code": code, "message": message})


_DEFAULT_PATHS = ((SURFACE_PLATFORM, "Platform calls"), (SURFACE_GATEWAY, "Coding agent gateway routes"))


def _default(kind: str) -> str:
    return SHIPPED_DEFAULTS[SURFACE_PLATFORM].get(kind, "none")


# The shipped defaults differ by path (email: masked on platform calls, recorded on gateway routes).
def _defaults(kind: str) -> list[dict[str, str]]:
    return [{"surface": surface, "label": label, "action": SHIPPED_DEFAULTS[surface].get(kind, "none")}
            for surface, label in _DEFAULT_PATHS]


def _choices(kind: str, settings: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    others = {key: value for key, value in settings.items() if key != kind}
    choices = {action: surface_actions(kind, {**others, kind: action}) for action in ACTIONS}
    return {**choices, ACTION_DEFAULT: surface_actions(kind, others)}


def _entry(info: ContentKind, settings: dict[str, str]) -> dict[str, Any]:
    stored = settings.get(info.kind)
    default = _default(info.kind)
    return {"kind": info.kind, "label": info.label, "action": stored or default,
            "default_action": default, "default_actions": _defaults(info.kind), "is_default": stored is None,
            "reroute_unavailable": reroute_unavailable(info.kind),
            "reroute_masked_at": reroute_masked_at(info.kind),
            "surface_defaults": surface_actions(info.kind, settings),
            "surface_choices": _choices(info.kind, settings)}


async def governance_aliases(db: AsyncSession) -> list[dict[str, str]]:
    return [{"alias": alias, "label": alias} for alias in sorted(await alias_approvals(db))]


async def handling_view(db: AsyncSession, workspace_id: str, *, can_edit: bool) -> dict[str, Any]:
    settings = await workspace_settings(db, workspace_id)
    return {"workspace_id": workspace_id, "can_edit": can_edit, "actions": list(ACTIONS),
            "governance_alias": await governance_alias(db, workspace_id),
            "governance_aliases": await governance_aliases(db),
            "kinds": [_entry(info, settings) for info in KINDS],
            "ner": await ner_view(db, workspace_id),
            "fixed": fixed_outcomes()}


# A kind edit to a rerouting action locks this row first, as clearing the alias does, so the two cannot interleave.
async def governance_row(db: AsyncSession, workspace_id: str) -> WorkspaceContentGovernance | None:
    return (await db.execute(select(WorkspaceContentGovernance).where(
        WorkspaceContentGovernance.workspace_id == workspace_id)
        .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()


# FOR UPDATE where the database has row locks: a concurrent edit of the same kind waits, then reads this edit's value.
async def stored_row(db: AsyncSession, workspace_id: str, kind: str) -> WorkspaceContentHandling | None:
    return (await db.execute(select(WorkspaceContentHandling).where(
        WorkspaceContentHandling.workspace_id == workspace_id, WorkspaceContentHandling.kind == kind)
        .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()


def _conflict() -> HTTPException:
    return HTTPException(status_code=409, detail={
        "code": CODE_CONFLICT, "message": "This setting was changed at the same time by someone else. Reload it and "
                                          "apply your change again."})


async def _apply(db: AsyncSession, write: Any) -> None:
    try:
        result = await write
    except IntegrityError:  # created by a concurrent edit meanwhile
        await db.rollback()
        raise _conflict() from None
    if result is not None and result.rowcount != 1:
        await db.rollback()
        raise _conflict()


async def _insert(db: AsyncSession, row: Any) -> None:
    db.add(row)
    await db.flush()


# Writes only while the row still holds the value read, so the audited old -> new is the real transition. No savepoint:
# write and audit row commit together, and a SQLite savepoint outside a driver transaction would commit on release.
async def _write(db: AsyncSession, row: WorkspaceContentHandling | None, workspace_id: str, kind: str,
                 new: str | None, user_id: str) -> None:
    table = WorkspaceContentHandling
    if row is None:
        await _apply(db, _insert(db, table(workspace_id=workspace_id, kind=kind, action=new, updated_by=user_id,
                                           updated_at=utc_now())))
        return
    unchanged = (table.id == row.id, table.action == row.action)
    if new is None:
        await _apply(db, db.execute(delete(table).where(*unchanged)))
    else:
        await _apply(db, db.execute(update(table).where(*unchanged).values(
            action=new, updated_by=user_id, updated_at=utc_now())))


def _audit(db: AsyncSession, user_id: str, workspace_id: str, kind: str, old: str | None, new: str | None) -> None:
    db.add(AuditLog(user_id=user_id, action=AUDIT_ACTION, resource_type=AUDIT_RESOURCE,
                    resource_id=f"{workspace_id}:{kind}", project_id=workspace_id,
                    details={"workspace_id": workspace_id, "kind": kind, "old": old, "new": new}))


def _label(action: str | None, kind: str) -> str:
    return action if action else f"{ACTION_DEFAULT}({_default(kind)})"


async def set_handling(db: AsyncSession, workspace_id: str, kind: str, body: Any, *, user_id: str) -> dict[str, Any]:
    info = next((item for item in KINDS if item.kind == kind), None)
    if info is None:
        raise _invalid(CODE_KIND_UNKNOWN, "This content kind is not configurable.")
    action = body.get("action") if isinstance(body, dict) else None
    if action != ACTION_DEFAULT and action not in ACTIONS:
        raise _invalid(CODE_ACTION_INVALID, f"The action is one of {', '.join(ACTIONS)} or {ACTION_DEFAULT}.")
    if action in REROUTING and await governance_row(db, workspace_id) is None:
        raise _invalid(CODE_ALIAS_REQUIRED, "Reroute sends the content to the Workspace's governance alias: set it "
                                            "first.")
    new = None if action == ACTION_DEFAULT else action
    await require_languages(db, workspace_id, kind, new)
    row = await stored_row(db, workspace_id, kind)
    old = row.action if row is not None else None
    if old != new:
        await _write(db, row, workspace_id, kind, new, user_id)
        _audit(db, user_id, workspace_id, kind, _label(old, kind), _label(new, kind))
        await db.flush()
    return _entry(info, await workspace_settings(db, workspace_id))


async def _rerouting_kinds(db: AsyncSession, workspace_id: str) -> list[str]:
    return sorted(kind for kind, action in (await workspace_settings(db, workspace_id)).items()
                  if action in REROUTING)


async def set_governance_alias(db: AsyncSession, workspace_id: str, body: Any, *, user_id: str) -> dict[str, Any]:
    if not isinstance(body, dict) or "alias" not in body:
        raise _invalid(CODE_ALIAS_UNKNOWN, "The body names the governance alias, or null to clear it.")
    alias = body["alias"].strip() if isinstance(body["alias"], str) else body["alias"]
    if alias is not None and (not isinstance(alias, str) or alias not in await alias_approvals(db)):
        raise _invalid(CODE_ALIAS_UNKNOWN, "The alias is not a model alias of an active model gateway.")
    row = await governance_row(db, workspace_id)
    old = row.governance_alias if row is not None else None
    if alias is None and old is not None and (rerouting := await _rerouting_kinds(db, workspace_id)):
        raise HTTPException(status_code=409, detail={
            "code": CODE_ALIAS_IN_USE, "kinds": rerouting,
            "message": "Kinds still reroute to the governance alias; set them to another action first."})
    if old != alias:
        table = WorkspaceContentGovernance
        unchanged = (table.workspace_id == workspace_id, table.governance_alias == old)
        if row is None:
            await _apply(db, _insert(db, table(workspace_id=workspace_id, governance_alias=alias,
                                               updated_by=user_id, updated_at=utc_now())))
        elif alias is None:
            await _apply(db, db.execute(delete(table).where(*unchanged)))
        else:
            await _apply(db, db.execute(update(table).where(*unchanged).values(
                governance_alias=alias, updated_by=user_id, updated_at=utc_now())))
        _audit(db, user_id, workspace_id, GOVERNANCE_ALIAS, old, alias)
        await db.flush()
    return {"workspace_id": workspace_id, "governance_alias": alias}


__all__ = ["AUDIT_ACTION", "CODE_CONFLICT", "governance_aliases", "governance_row", "handling_view",
           "set_governance_alias", "set_handling", "stored_row"]
