"""Agent checks kept per Workspace: made by a person, changed as a new version, approved under four eyes (who wrote or
changed a version never approves it), rejected with a reason, switched on and off with a reason."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, TeamProject
from ...models.runtime import AgentCheck, TeamAgentCheck
from ...time_utils import utc_now
from ..check_proposal_store.rules import APPROVERS, CheckProposalRefusedError, authors, reason_refusal
from .scope import normalized

PROPOSED, APPROVED, SUPERSEDED, REJECTED = "proposed", "approved", "superseded", "rejected"
SEVERITIES = ("blocking", "warning")
MAX_NAME = 120
MAX_RULE = 1000
FIELDS = ("name", "rule", "scope", "severity")
TEAM_OFF_KEY = "team_agent_checks_off"


# Whose checks: a Workspace's (AgentCheck) or a team's (TeamAgentCheck); the same rules hold for both.
@dataclass(frozen=True)
class Owner:
    model: Any
    column: str
    id: str

    def where(self) -> Any:
        return getattr(self.model, self.column) == self.id

    def new(self, **values: Any) -> Any:
        return self.model(**{self.column: self.id}, **values)


def workspace(workspace_id: str) -> Owner:
    return Owner(AgentCheck, "workspace_id", workspace_id)


def team(team_id: str) -> Owner:
    return Owner(TeamAgentCheck, "team_id", team_id)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].strip("-")


def _fields(values: dict[str, Any], current: dict[str, Any] | None = None) -> dict[str, Any]:
    found = {**(current or {}), **{key: values[key] for key in FIELDS if key in values}}
    name = " ".join(str(found.get("name") or "").split())
    rule = str(found.get("rule") or "").strip()
    if not name or len(name) > MAX_NAME or not _slug(name):
        raise CheckProposalRefusedError("invalid_name", f"A check is named in up to {MAX_NAME} characters; instead "
                                        "give it a short name.", 422)
    if not rule or len(rule) > MAX_RULE:
        raise CheckProposalRefusedError("invalid_rule", f"The rule says in up to {MAX_RULE} characters what a pull "
                                        "request must or must not do; instead write it in those words.", 422)
    if found.get("severity", "warning") not in SEVERITIES:
        raise CheckProposalRefusedError("invalid_severity", "A check is blocking or a warning; instead choose one.",
                                        422)
    return {"name": name, "rule": rule, "scope": normalized(found.get("scope")),
            "severity": str(found.get("severity") or "warning")}


def view(row: Any) -> dict[str, Any]:
    owner = {"team_id": row.team_id} if isinstance(row, TeamAgentCheck) else {"workspace_id": row.workspace_id}
    return {"id": row.id, **owner, "key": row.key, "version": row.version, "name": row.name,
            "rule": row.rule, "scope": dict(row.scope or {}), "severity": row.severity, "state": row.state,
            "enabled": row.enabled, "author": dict(row.author or {}), "edits": list(row.edits or []),
            "decision": row.decision, "created_at": row.created_at.isoformat() if row.created_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None}


async def _row(db: AsyncSession, owner: Owner, check_id: str) -> Any:
    found = await db.get(owner.model, check_id)
    if found is None or getattr(found, owner.column) != owner.id:
        raise CheckProposalRefusedError("not_found", "No such agent check here.", 404)
    return found


async def _versions(db: AsyncSession, owner: Owner, key: str) -> list[Any]:
    return list((await db.execute(select(owner.model).where(owner.where(), owner.model.key == key)
                                  .order_by(owner.model.version))).scalars())


def _may(may_approve: bool, what: str) -> None:
    if not may_approve:
        raise CheckProposalRefusedError("approver_permission_missing", f"Only {APPROVERS}, or for a team's check the "
                                        f"team's owners and admins, may {what} agent checks; instead ask one of "
                                        "them.", 403)


async def _saved(db: AsyncSession, row: Any) -> dict[str, Any]:
    row.updated_at = utc_now()
    await db.flush()
    return view(row)


def _taken() -> CheckProposalRefusedError:
    return CheckProposalRefusedError("key_taken", "A check of this name exists; instead change that check.")


async def create(db: AsyncSession, owner: Owner, values: dict[str, Any], *, user_id: str,
                 may_approve: bool) -> dict[str, Any]:
    _may(may_approve, "write")
    fields = _fields(values)
    key = _slug(fields["name"])
    if await _versions(db, owner, key):
        raise _taken()
    row = owner.new(key=key, version=1, state=PROPOSED, enabled=True, author={"kind": "person", "user_id": user_id},
                    edits=[], **fields)
    try:
        async with db.begin_nested():
            db.add(row)
            await db.flush()
    except IntegrityError:  # the same name made at the same moment
        raise _taken() from None
    return await _saved(db, row)


async def change(db: AsyncSession, owner: Owner, check_id: str, values: dict[str, Any], *, user_id: str,
                 may_approve: bool) -> dict[str, Any]:
    # A proposed version is changed in place; an approved one stays in force while its next version waits.
    _may(may_approve, "change")
    row = await _row(db, owner, check_id)
    current = {"name": row.name, "rule": row.rule, "scope": dict(row.scope or {}), "severity": row.severity}
    fields = _fields(values, current)
    changed = sorted(key for key in FIELDS if fields[key] != current[key])
    if not changed:
        raise CheckProposalRefusedError("no_change", "Nothing differs from this version; instead change a field.", 422)
    if row.state == PROPOSED:
        for key, value in fields.items():
            setattr(row, key, value)
        row.edits = [*list(row.edits or []), {"by": user_id, "at": utc_now().isoformat(), "fields": changed}]
        return await _saved(db, row)
    versions = await _versions(db, owner, row.key)
    if row.state != APPROVED or any(item.state == PROPOSED for item in versions):
        raise CheckProposalRefusedError("not_current", "Only the approved version is changed, and only while no "
                                        "other change waits; instead change the proposed version.")
    newer = owner.new(key=row.key, version=max(item.version for item in versions) + 1, state=PROPOSED,
                      enabled=row.enabled, author={"kind": "person", "user_id": user_id}, edits=[], **fields)
    db.add(newer)
    return await _saved(db, newer)


async def approve(db: AsyncSession, owner: Owner, check_id: str, *, user_id: str, may_approve: bool,
                  note: str = "") -> dict[str, Any]:
    row = await _row(db, owner, check_id)
    if row.state != PROPOSED:
        raise CheckProposalRefusedError("not_proposed", f"This version is {row.state}; only a proposed one is "
                                        "approved.")
    _may(may_approve, "approve")
    if user_id in authors(view(row)):
        raise CheckProposalRefusedError("four_eyes_required", "You wrote or changed this version, so a second "
                                        "person approves it; instead ask another approver.", 403)
    for older in await _versions(db, owner, row.key):
        if older.state == APPROVED:
            older.state = SUPERSEDED
            row.enabled = older.enabled  # a switch made while this version waited stays as it was
    row.state = APPROVED
    row.decision = {"state": APPROVED, "by": user_id, "at": utc_now().isoformat(), "reason": note.strip()[:500]}
    return await _saved(db, row)


async def reject(db: AsyncSession, owner: Owner, check_id: str, *, user_id: str, may_approve: bool,
                 reason: str) -> dict[str, Any]:
    row = await _row(db, owner, check_id)
    if row.state != PROPOSED:
        raise CheckProposalRefusedError("not_proposed", "Only a proposed version is rejected.")
    _may(may_approve, "decide on")
    if refusal := reason_refusal(reason):
        raise refusal
    row.state = REJECTED
    row.decision = {"state": REJECTED, "by": user_id, "at": utc_now().isoformat(), "reason": reason.strip()[:500]}
    return await _saved(db, row)


async def set_enabled(db: AsyncSession, owner: Owner, check_id: str, *, user_id: str, may_approve: bool,
                      value: bool, reason: str) -> dict[str, Any]:
    row = await _row(db, owner, check_id)
    if row.state != APPROVED:
        raise CheckProposalRefusedError("not_approved", "Only the approved version is switched on or off.")
    _may(may_approve, "switch")
    if refusal := reason_refusal(reason):
        raise refusal
    row.enabled = bool(value)
    row.edits = [*list(row.edits or []), {"by": user_id, "at": utc_now().isoformat(), "fields": ["enabled"],
                                          "reason": reason.strip()[:500]}]
    return await _saved(db, row)


async def list_checks(db: AsyncSession, owner: Owner) -> dict[str, Any]:
    model = owner.model
    rows = (await db.execute(select(model).where(owner.where(), model.state.in_((PROPOSED, APPROVED)))
                             .order_by(model.key, model.version))).scalars().all()
    counts = dict((await db.execute(select(model.state, func.count()).where(owner.where())
                                    .group_by(model.state))).all())
    return {"items": [view(row) for row in rows],
            "counts": {state: int(counts.get(state, 0)) for state in (PROPOSED, APPROVED, SUPERSEDED, REJECTED)}}


async def history(db: AsyncSession, owner: Owner, check_id: str) -> list[dict[str, Any]]:
    row = await _row(db, owner, check_id)
    return [view(item) for item in await _versions(db, owner, row.key)]


def team_name(row: Any) -> str:
    return f"{row.team_id}/{row.key}"


def switched_off_here(project: Project | None) -> dict[str, Any]:
    stored = dict(dict(getattr(project, "config", None) or {}).get(TEAM_OFF_KEY) or {})
    return {name: value for name, value in stored.items() if isinstance(value, dict)}


async def set_team_check_here(db: AsyncSession, workspace_id: str, team_check_id: str, *, user_id: str,
                              may_approve: bool, value: bool, reason: str) -> dict[str, Any]:
    # A Workspace's approver switches a linked team's check off for this Workspace's pull requests only.
    from sqlalchemy.orm.attributes import flag_modified

    _may(may_approve, "switch")
    row = await db.get(TeamAgentCheck, team_check_id)
    linked = row is not None and await db.scalar(select(func.count()).select_from(TeamProject).where(
        TeamProject.team_id == row.team_id, TeamProject.project_id == workspace_id))
    if not linked:
        raise CheckProposalRefusedError("not_found", "No such check of a team linked to this Workspace.", 404)
    if refusal := reason_refusal(reason):
        raise refusal
    project = await db.get(Project, workspace_id)
    off = switched_off_here(project)
    if value:
        off.pop(team_name(row), None)
    else:
        off[team_name(row)] = {"by": user_id, "at": utc_now().isoformat(), "reason": reason.strip()[:500]}
    project.config = {**dict(project.config or {}), TEAM_OFF_KEY: off}
    flag_modified(project, "config")
    await db.flush()
    return {**view(row), "off_here": not value}


async def active(db: AsyncSession, workspace_id: str) -> list[Any]:
    # The Workspace's own checks, then those of every team linked to it that this Workspace did not switch off.
    own = (await db.execute(select(AgentCheck).where(
        AgentCheck.workspace_id == workspace_id, AgentCheck.state == APPROVED, AgentCheck.enabled.is_(True),
    ).order_by(AgentCheck.key))).scalars().all()
    teams = select(TeamProject.team_id).where(TeamProject.project_id == workspace_id)
    shared = (await db.execute(select(TeamAgentCheck).where(
        TeamAgentCheck.team_id.in_(teams), TeamAgentCheck.state == APPROVED, TeamAgentCheck.enabled.is_(True),
    ).order_by(TeamAgentCheck.team_id, TeamAgentCheck.key))).scalars().all()
    off = switched_off_here(await db.get(Project, workspace_id))
    return [*own, *(row for row in shared if team_name(row) not in off)]


__all__ = ["APPROVED", "PROPOSED", "REJECTED", "SEVERITIES", "SUPERSEDED", "Owner", "active", "approve", "change",
           "create", "history", "list_checks", "reject", "set_enabled", "set_team_check_here", "switched_off_here",
           "team", "team_name", "view", "workspace"]
