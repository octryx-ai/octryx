"""The chat bootstrap: the sidebar, the launch controls and the selected thread for one person."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, User
from ...models import Session as AgentSession
from ...services.access_control import workspace_visible
from ...services.agent_mode import list_agent_modes, serialize_agent_mode
from ...services.project.default_workspace import default_workspace_id
from ...services.project.new_chat_workspace import new_chat_workspace
from ...services.session.turn_tasks import effective_session_status
from ..branding.store import load_branding_config
from ._agent_catalog import list_chat_agent_catalog
from ._launch_surface import build_chat_launch_surface, load_user_role_names, serialize_current_user
from ._runtime_selection import AUTOMATIC_RUNTIME_LABEL, resolve_chat_runtime_selection
from ._selected_session import SelectedThreadRows
from ._selected_view_fields import build_selected_view_fields
from ._thread_order import sort_datetime_value
from ._thread_pages import (
    count_chat_thread_groups,
    list_visible_chat_projects,
    load_descendant_sessions,
    load_initial_chat_thread_pages,
    serialize_active_thread_groups,
)
from ._thread_payload import serialize_thread_row
from ._thread_rows import build_chat_thread_rows
from ._thread_visibility import with_thread_visibility_memo
from .thread_lookup import resolve_root_session
from .thread_scope import count_archived_threads

__all__ = ["build_chat_state"]


@dataclass(frozen=True, kw_only=True)
class _ChatThreads:
    selected_session: AgentSession | None
    requested_session_missing: bool
    selected: SelectedThreadRows
    active_groups: list[dict[str, Any]]
    archived_rows: list[dict[str, Any]]


async def _load_sorted_thread_sessions(
    db: AsyncSession, *, user: User, selected_session: AgentSession | None
) -> tuple[list[AgentSession], dict[str, int]]:
    root = await resolve_root_session(db, selected_session)
    group_counts = await count_chat_thread_groups(db, user=user)
    top_level_sessions = await load_initial_chat_thread_pages(db, user=user, group_counts_by_project_id=group_counts)
    sessions_by_id = {session.id: session for session in top_level_sessions}
    if root:
        sessions_by_id.setdefault(root.id, root)
        if effective_session_status(root).strip().lower() != "archived":
            group_id = str(root.project_id or "")
            group_counts[group_id] = max(1, group_counts.get(group_id, 0))
    for session in await load_descendant_sessions(db, user=user, top_level_session_ids=set(sessions_by_id)):
        sessions_by_id[session.id] = session
    if selected_session:
        sessions_by_id.setdefault(selected_session.id, selected_session)
    sessions = sorted(
        sessions_by_id.values(), key=lambda session: sort_datetime_value(session.last_activity_at), reverse=True
    )
    return sessions, group_counts


async def _load_chat_threads(
    db: AsyncSession, *, user: User, session_id: str | None, new_thread: bool
) -> _ChatThreads:
    selected_session = None
    if session_id and not new_thread:
        selected_session = (
            await db.execute(select(AgentSession).where(AgentSession.id == session_id, AgentSession.user_id == user.id))
        ).scalar_one_or_none()
    # A requested thread that does not exist or is not the user's is reported, never swapped for another thread.
    requested_session_missing = bool(session_id and not new_thread and selected_session is None)
    sessions, group_counts = await _load_sorted_thread_sessions(db, user=user, selected_session=selected_session)
    if not selected_session and sessions and not new_thread and not requested_session_missing:
        selected_session = sessions[0]

    row_payload = await build_chat_thread_rows(
        db,
        sessions=sessions,
        selected_session=selected_session,
        automatic_runtime_label=AUTOMATIC_RUNTIME_LABEL,
    )
    active_rows: list[dict[str, Any]] = []
    archived_rows: list[dict[str, Any]] = []
    for row in row_payload.rows:
        is_archived = str(row.get("status") or "").strip().lower() == "archived"
        (archived_rows if is_archived else active_rows).append(row)
    active_groups, top_level_active_rows = serialize_active_thread_groups(
        active_session_rows=active_rows,
        archived_session_rows=archived_rows,
        group_counts_by_project_id=group_counts,
    )
    return _ChatThreads(
        selected_session=selected_session,
        requested_session_missing=requested_session_missing,
        selected=SelectedThreadRows(
            selected_row=row_payload.selected_row,
            top_level_active_rows=top_level_active_rows,
            task_run_map=row_payload.task_run_map,
            latest_task_run_by_session_id=row_payload.latest_task_run_by_session_id,
        ),
        active_groups=active_groups,
        archived_rows=archived_rows,
    )


async def _offered_project_id(
    db: AsyncSession, *, user: User, projects: list[Project], project_id: str, new_thread: bool
) -> str:
    # An unknown Workspace and one the person is no member of are not selected: the chat opens as without one,
    # and nothing of a foreign Workspace (its runtimes, agents, archive state) shapes the answer.
    if not project_id or not await workspace_visible(db, user.id, project_id):
        return ""
    if not new_thread:
        return project_id
    # A new chat never starts in an archived Workspace (e.g. the one of the latest thread, which "New chat"
    # passes on): the default Workspace, else the person's only one, else none.
    return await new_chat_workspace(
        db, user=user, project_id=project_id, active_workspace_ids=[project.id for project in projects]
    )


async def _serialize_projects(db: AsyncSession, *, user: User, projects: list[Project]) -> list[dict[str, Any]]:
    # The person's own private Workspace is their default; the Instance default only without one.
    own_private = next(
        (
            project
            for project in projects
            if project.access_mode == "private" and str(project.owner_user_id) == str(user.id)
        ),
        None,
    )
    default_project_id = own_private.id if own_private is not None else await default_workspace_id(db)
    return [
        {
            "id": project.id,
            "name": "Private" if project is own_private else project.name,
            "isDefault": project.id == default_project_id,
            "private": project is own_private,
        }
        for project in projects
    ]


async def _shell_fields(
    db: AsyncSession, *, user: User, projects: list[dict[str, Any]], catalog_project_id: str | None, new_thread: bool
) -> dict[str, Any]:
    user_roles = await load_user_role_names(db, user)
    agent_options, agent_groups = await list_chat_agent_catalog(db, user=user, project_id=catalog_project_id)
    return {
        "currentUser": serialize_current_user(user, user_roles=user_roles),
        "launchSurface": build_chat_launch_surface(user_roles=user_roles, project_options=projects),
        "branding": load_branding_config(),
        "archivedThreadCount": await count_archived_threads(db, user=user),
        "agentModes": [serialize_agent_mode(mode) for mode in list_agent_modes()],
        "projects": projects,
        "new_thread": new_thread,
        "newThread": new_thread,
        "settingsUrl": "/admin/settings",
        "toolsUrl": "/admin/tools",
        "controlPlaneUrl": "/chat?area=admin&tab=providers",
        "dashboardUrl": "/chat",
        "agentOptions": agent_options,
        "agentGroups": agent_groups,
    }


@with_thread_visibility_memo
async def build_chat_state(
    db: AsyncSession,
    *,
    user: User,
    session_id: str | None = None,
    project_id: str = "",
    runtime_target_id: str = "",
    agent_id: str = "",
    agent_type: str = "",
    new_thread: bool = False,
) -> dict[str, Any]:
    projects = await list_visible_chat_projects(db, user=user)
    threads = await _load_chat_threads(db, user=user, session_id=session_id, new_thread=new_thread)
    selected_session = threads.selected_session
    selection = await resolve_chat_runtime_selection(
        db,
        user=user,
        selected_session=selected_session,
        new_thread=new_thread,
        project_id=await _offered_project_id(
            db, user=user, projects=projects, project_id=project_id, new_thread=new_thread
        ),
        runtime_target_id=runtime_target_id,
        agent_id=agent_id,
        agent_type=agent_type,
    )
    selected_fields = await build_selected_view_fields(
        db,
        user=user,
        selected_session=selected_session,
        selection=selection,
        threads=threads.selected,
        requested_session_missing=threads.requested_session_missing,
        requested_agent_id=agent_id,
    )
    catalog_project_id = str(selection.selected_project_id or "").strip() or (
        selected_session.project_id if selected_session else None
    )
    shell = await _shell_fields(
        db,
        user=user,
        projects=await _serialize_projects(db, user=user, projects=projects),
        catalog_project_id=catalog_project_id or None,
        new_thread=new_thread,
    )
    return {
        **shell,
        "activeThreadGroups": threads.active_groups,
        "archivedThreads": [serialize_thread_row(row) for row in threads.archived_rows],
        **selected_fields,
    }
