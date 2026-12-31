"""Bring the stored role catalog up to the shipped one, without ever extending a role an admin adapted."""
from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models.runtime.work_role_model import (
    DELIVERY_ALL,
    WorkRole,
    WorkRoleAuditEvent,
    WorkRoleFunction,
    WorkRoleFunctionLink,
)
from .catalog import ADDED_FUNCTIONS, SEED_FUNCTIONS, SEED_ROLES, SeedFunction, SeedRole
from .catalog_lock import lock_role_catalog

logger = logging.getLogger(__name__)

UPGRADE_ACTION = "role.seed_upgraded"
UPGRADE_REASON = "New standard functions for an unchanged built-in role"


class _Extension(NamedTuple):
    role: WorkRole
    earlier: set[str]
    granted: list[str]


def _function_unchanged(row: WorkRoleFunction, seed: SeedFunction) -> bool:
    return (bool(row.built_in) and (row.version, row.tools_version) == (1, 1) and row.updated_by is None
            and (row.name, row.description) == (seed.name, seed.description)
            and list(row.tools_json or []) == list(seed.tools))


def _role_unchanged(row: WorkRole, seed: SeedRole) -> bool:
    # Every admin edit raises ``version``; the fields are compared too, so a change made any other way also counts.
    policy = row.command_policy_json or {}
    return (bool(row.built_in and row.is_active) and row.version == 1 and row.updated_by is None
            and (row.name, row.description) == (seed.name, seed.description)
            and row.delivery_connections == DELIVERY_ALL and not row.connection_ids_json
            and not row.trusted and not policy.get("allow") and not policy.get("deny"))


def _unchanged_keys(functions: dict[str, WorkRoleFunction]) -> set[str]:
    return {seed.key for seed in SEED_FUNCTIONS
            if seed.key in functions and _function_unchanged(functions[seed.key], seed)}


async def _stored_roles(db: AsyncSession) -> dict[str, WorkRole]:
    rows = await db.execute(select(WorkRole).where(WorkRole.project_id.is_(None)).order_by(WorkRole.key)
                            .execution_options(populate_existing=True))
    return {row.key: row for row in rows.scalars().all()}


async def _stored_functions(db: AsyncSession) -> dict[str, WorkRoleFunction]:
    rows = await db.execute(select(WorkRoleFunction).where(WorkRoleFunction.project_id.is_(None))
                            .execution_options(populate_existing=True))
    return {row.key: row for row in rows.scalars().all()}


async def _with_missing_functions(db: AsyncSession, seeds: Iterable[SeedFunction]) -> dict[str, WorkRoleFunction]:
    functions = await _stored_functions(db)
    for seed in seeds:
        if seed.key not in functions:
            functions[seed.key] = WorkRoleFunction(key=seed.key, name=seed.name, description=seed.description,
                                                   built_in=True, tools_json=list(seed.tools))
            db.add(functions[seed.key])
    await db.flush()
    return functions


async def _extensions(db: AsyncSession, roles: dict[str, WorkRole],
                      functions: dict[str, WorkRoleFunction]) -> list[_Extension]:
    # The standard roles that still are what the earlier catalog seeded: the role, its exact set of functions and each
    # of those functions.
    unchanged = _unchanged_keys(functions)
    keys = {row.id: key for key, row in functions.items()}
    found = []
    for seed in SEED_ROLES:
        role, added = roles.get(seed.key), ADDED_FUNCTIONS.intersection(seed.functions)
        granted = sorted(added & unchanged)
        if role is None or not granted or not _role_unchanged(role, seed):
            continue
        linked = (await db.execute(select(WorkRoleFunctionLink.function_id).where(
            WorkRoleFunctionLink.role_id == role.id))).scalars().all()
        earlier = set(seed.functions) - added
        if {keys.get(function_id) for function_id in linked} == earlier and earlier <= unchanged:
            found.append(_Extension(role, earlier, granted))
    return found


async def _extend_unchanged_roles(db: AsyncSession, functions: dict[str, WorkRoleFunction]) -> None:
    # Only under the catalog lock. The raised version makes this happen once per role.
    for role, earlier, granted in await _extensions(db, await _stored_roles(db), functions):
        db.add_all(WorkRoleFunctionLink(role_id=role.id, function_id=functions[key].id) for key in granted)
        role.version += 1
        db.add(WorkRoleAuditEvent(
            action=UPGRADE_ACTION, target_type="role", target_id=role.id, target_label=role.name,
            before_json={"function_keys": sorted(earlier)}, after_json={"function_keys": sorted({*earlier, *granted})},
            reason=UPGRADE_REASON))
    await db.flush()


async def _upgrade_due(db: AsyncSession) -> bool:
    roles = await _stored_roles(db)
    if not any(role.built_in for role in roles.values()):
        return False
    functions = await _stored_functions(db)
    return not ADDED_FUNCTIONS <= functions.keys() or bool(await _extensions(db, roles, functions))


async def _locked_for_upgrade(db: AsyncSession) -> bool:
    if await lock_role_catalog(db):
        return True
    logger.warning("[seed] The work role catalog is in use: no role was extended, the next platform start tries again")
    return False


async def upgrade_seed_catalog(db: AsyncSession) -> None:
    # At the platform start: the functions added since the baseline migration. The migrations seed the roles, so an
    # empty catalog stays empty and a role that is gone stays gone. The first look only spares a start with nothing to
    # do the lock; what is upgraded is decided again under it.
    if await _upgrade_due(db) and await _locked_for_upgrade(db) and await _upgrade_due(db):
        functions = await _with_missing_functions(db, (seed for seed in SEED_FUNCTIONS if seed.key in ADDED_FUNCTIONS))
        await _extend_unchanged_roles(db, functions)


async def ensure_seed_catalog(db: AsyncSession) -> None:
    # The whole shipped catalog, also on a database the migrations did not seed.
    functions = await _with_missing_functions(db, SEED_FUNCTIONS)
    if await _extensions(db, await _stored_roles(db), functions) and await _locked_for_upgrade(db):
        functions = await _stored_functions(db)
        await _extend_unchanged_roles(db, functions)
    roles, unchanged = await _stored_roles(db), _unchanged_keys(functions)
    for seed in SEED_ROLES:
        if seed.key in roles:
            continue
        role = WorkRole(key=seed.key, name=seed.name, description=seed.description, built_in=True,
                        command_policy_json={"allow": [], "deny": []}, connection_ids_json=[])
        db.add(role)
        await db.flush()
        # An admin's own function may already use the key of an added one: never grant that.
        db.add_all(WorkRoleFunctionLink(role_id=role.id, function_id=functions[key].id) for key in seed.functions
                   if key not in ADDED_FUNCTIONS or key in unchanged)
    await db.flush()


__all__ = ["ensure_seed_catalog", "upgrade_seed_catalog"]
