"""The seed functions and roles as the role model offers them, and what a built-in role must keep."""
from __future__ import annotations

from ..work_role_seeds.catalog import (
    ASSIGN_ROLES,
    DECIDE_AS_PO,
    READ,
    SEED_FUNCTIONS,
    SEED_ROLES,
    WORKSPACE_SETTINGS,
    SeedFunction,
    SeedRole,
)
from ..work_role_seeds.seeding import ensure_seed_catalog

#: The role keys a ``role:<key>`` decider or handoff owner may name.
WORK_ROLE_KEYS: frozenset[str] = frozenset(role.key for role in SEED_ROLES)

#: A built-in role that keeps the platform manageable cannot lose these functions (board 8).
PROTECTED_FUNCTIONS: dict[str, frozenset[str]] = {"workspace_admin": frozenset({ASSIGN_ROLES, WORKSPACE_SETTINGS})}

__all__ = ["ASSIGN_ROLES", "DECIDE_AS_PO", "PROTECTED_FUNCTIONS", "READ", "SEED_FUNCTIONS", "SEED_ROLES",
           "SeedFunction", "SeedRole", "WORK_ROLE_KEYS", "ensure_seed_catalog"]
