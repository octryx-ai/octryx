"""The Workspaces a person has a role in, and through which grants."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import (
    IdentityGroup,
    Project,
    ProjectGroup,
    ProjectGroupRoleAssignment,
    ProjectUserRoleAssignment,
    Role,
    UserGroup,
    UserProject,
    UserRole,
)
from .private_workspace import OWNER_ROLE, hidden_private_ids, owned_private_workspace
from .role_grants import granted_roles, merged_roles, normalized_role, roles_by_rule

_Access = dict[str, dict[str, object]]


def _entry(project_id: str, name: str, roles: list[str], source: str) -> dict[str, object]:
    return {"id": project_id, "name": name, "role": roles[0], "project_roles": roles, "source": source}


def _add_roles(entry: dict[str, object], roles: list[str]) -> None:
    current = merged_roles(list(entry["project_roles"]), roles)
    entry.update({"project_roles": current, "role": current[0]})


def _add_group_name(entry: dict[str, object], group_name: str) -> None:
    names = {name.strip() for name in str(entry.get("group") or "").split(",") if name.strip()}
    entry["group"] = ", ".join(sorted(names | {group_name})) if names else group_name


async def _direct_access(db: AsyncSession, user_id: str) -> _Access:
    rows = await db.execute(
        select(Project.id, Project.name, ProjectUserRoleAssignment.role_name, UserProject.role)
        .join(UserProject, UserProject.project_id == Project.id)
        .outerjoin(
            ProjectUserRoleAssignment,
            (ProjectUserRoleAssignment.user_id == UserProject.user_id)
            & (ProjectUserRoleAssignment.project_id == UserProject.project_id),
        )
        .where(UserProject.user_id == user_id)
        .order_by(Project.name.asc(), ProjectUserRoleAssignment.role_name.asc())
    )
    grants: dict[str, tuple[str, str | None, list[str]]] = {}
    for project_id, name, role_name, primary_role in rows.all():
        roles = grants.setdefault(project_id, (name, primary_role, []))[2]
        if role_name is not None:
            roles.append(role_name)
    return {project_id: _entry(project_id, name, granted_roles(roles, primary_role), "direct")
            for project_id, (name, primary_role, roles) in grants.items()}


async def _group_grants(db: AsyncSession, user_id: str) -> list[tuple[str, str, str, list[str]]]:
    # One (project, name, group, roles) per grant, by project name, then group name.
    rows = await db.execute(
        select(Project.id, Project.name, ProjectGroupRoleAssignment.role_name, ProjectGroup.role, IdentityGroup.name)
        .join(ProjectGroup, ProjectGroup.project_id == Project.id)
        .join(IdentityGroup, IdentityGroup.id == ProjectGroup.group_id)
        .join(UserGroup, UserGroup.group_id == IdentityGroup.id)
        .outerjoin(
            ProjectGroupRoleAssignment,
            (ProjectGroupRoleAssignment.group_id == ProjectGroup.group_id)
            & (ProjectGroupRoleAssignment.project_id == ProjectGroup.project_id),
        )
        .where(UserGroup.user_id == user_id, IdentityGroup.is_active.is_(True), Project.is_active.is_(True))
        .order_by(Project.name.asc(), IdentityGroup.name.asc(), ProjectGroupRoleAssignment.role_name.asc())
    )
    grants: dict[tuple[str, str], tuple[str, str | None, list[str]]] = {}
    for project_id, name, role_name, primary_role, group_name in rows.all():
        roles = grants.setdefault((project_id, group_name), (name, primary_role, []))[2]
        if role_name is not None:
            roles.append(role_name)
    return [(project_id, name, group_name, granted_roles(roles, primary_role))
            for (project_id, group_name), (name, primary_role, roles) in grants.items()]


async def _add_group_access(db: AsyncSession, user_id: str, access: _Access) -> None:
    for project_id, name, group_name, roles in await _group_grants(db, user_id):
        entry = access.get(project_id)
        if entry is None:
            entry = access[project_id] = _entry(project_id, name, roles, "group")
        else:
            entry["source"] = "direct,group"
            _add_roles(entry, roles)
        _add_group_name(entry, group_name)


async def _add_rule_access(db: AsyncSession, user_id: str, access: _Access) -> None:
    held = await db.execute(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    )
    user_roles = {role for name in held.scalars() if (role := normalized_role(name))}
    known = await db.execute(select(Role.id, Role.name))
    role_names = {role_id: role for role_id, name in known.all() if (role := normalized_role(name))}
    projects = await db.execute(
        select(Project.id, Project.name, Project.config)
        .where(Project.is_active.is_(True)).order_by(Project.name.asc())
    )
    for project_id, name, config in projects.all():
        roles = roles_by_rule(config, user_roles, role_names)
        if not roles:
            continue
        entry = access.get(project_id)
        if entry is None:
            access[project_id] = _entry(project_id, name, roles, "role")
        else:
            entry["source"] = f"{entry['source']},role"
            _add_roles(entry, roles)


async def _apply_private_rule(db: AsyncSession, user_id: str, access: _Access) -> None:
    # A private Workspace: only its owner, whatever memberships, groups or role rules say.
    for project_id in await hidden_private_ids(db, user_id):
        access.pop(project_id, None)
    own = await owned_private_workspace(db, user_id)
    if own is not None and own.id in access:
        access[own.id].update({"role": OWNER_ROLE, "project_roles": [OWNER_ROLE], "source": "direct", "private": True})


async def get_project_access_details(user_id: str, db: AsyncSession) -> list[dict[str, object]]:
    access = await _direct_access(db, user_id)
    await _add_group_access(db, user_id, access)
    await _add_rule_access(db, user_id, access)
    await _apply_private_rule(db, user_id, access)
    return sorted(access.values(), key=lambda item: str(item["name"]))


async def get_user_project_ids(user_id: str, db: AsyncSession) -> list[str]:
    return [str(item["id"]) for item in await get_project_access_details(user_id, db)]


__all__ = ["get_project_access_details", "get_user_project_ids"]
