"""Whether a Workspace accepts session episodes and captures platform turns. Both are explicit configuration on the
Workspace row and default to no."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ....models import AuditLog, Project

EPISODE_POLICY_KEY = "knowledge_episode_policy"
POLICY_AUDIT_ACTION = "knowledge.episode_policy.update"
ACCEPT_SESSION_EPISODES = "accept_session_episodes"
CAPTURE_PLATFORM_TURNS = "capture_platform_turns"
# Who may return a session episode once the Workspace accepts them; anything else is denied.
EPISODE_WRITER_ROLES = frozenset({"member", "admin", "owner"})


def _policy_of(config: object) -> dict:
    policy = config.get(EPISODE_POLICY_KEY) if isinstance(config, dict) else None
    return policy if isinstance(policy, dict) else {}


def episodes_accepted_by(config: object) -> bool:
    return _policy_of(config).get(ACCEPT_SESSION_EPISODES) is True


def platform_turn_capture_by(config: object) -> bool:
    # The sub-setting alone never enables capture.
    policy = _policy_of(config)
    return policy.get(ACCEPT_SESSION_EPISODES) is True and policy.get(CAPTURE_PLATFORM_TURNS) is True


async def _workspace_config(db: AsyncSession, project_id: str) -> object:
    return (await db.execute(select(Project.config).where(Project.id == project_id))).scalar_one_or_none()


async def episodes_accepted(db: AsyncSession, project_id: str) -> bool:
    return episodes_accepted_by(await _workspace_config(db, project_id))


async def platform_turn_capture_enabled(db: AsyncSession, project_id: str) -> bool:
    return platform_turn_capture_by(await _workspace_config(db, project_id))


async def platform_turn_capture_stored(db: AsyncSession, project_id: str) -> bool:
    return _policy_of(await _workspace_config(db, project_id)).get(CAPTURE_PLATFORM_TURNS) is True


async def set_episode_policy(
    db: AsyncSession,
    project_id: str,
    *,
    accepted: bool | None = None,
    capture_platform_turns: bool | None = None,
    actor_id: str | None = None,
) -> None:
    # The audit records only the switch keys and their booleans, never any other text.
    project = await db.get(Project, project_id)
    if project is None:
        return
    config = dict(project.config or {})
    policy = dict(_policy_of(config))
    requested = {ACCEPT_SESSION_EPISODES: accepted, CAPTURE_PLATFORM_TURNS: capture_platform_turns}
    changes: dict[str, dict[str, bool]] = {}
    for key, value in requested.items():
        if value is None:
            continue
        old = policy.get(key) is True
        policy[key] = bool(value)
        if old != bool(value):
            changes[key] = {"old": old, "new": bool(value)}
    config[EPISODE_POLICY_KEY] = policy
    project.config = config
    flag_modified(project, "config")
    if actor_id is not None and changes:
        db.add(
            AuditLog(
                user_id=actor_id,
                action=POLICY_AUDIT_ACTION,
                resource_type="workspace",
                resource_id=project_id,
                details={"workspace_id": project_id, "changes": changes},
            )
        )
    await db.flush()


async def set_episodes_accepted(db: AsyncSession, project_id: str, *, accepted: bool) -> None:
    await set_episode_policy(db, project_id, accepted=accepted)


__all__ = [
    "ACCEPT_SESSION_EPISODES",
    "CAPTURE_PLATFORM_TURNS",
    "EPISODE_POLICY_KEY",
    "EPISODE_WRITER_ROLES",
    "POLICY_AUDIT_ACTION",
    "episodes_accepted",
    "episodes_accepted_by",
    "platform_turn_capture_by",
    "platform_turn_capture_enabled",
    "platform_turn_capture_stored",
    "set_episode_policy",
    "set_episodes_accepted",
]
