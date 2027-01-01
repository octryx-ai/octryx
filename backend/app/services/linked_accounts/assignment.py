"""Resolve explicit account preferences without treating a lookup as permission to read a task."""

from sqlalchemy import and_, case, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import UserLinkedAccount, WorkItem, WorkItemSyncConfig
from ...work_sources import SHIPPED_WORK_SOURCES
from ..named_connections.contract import DEFAULT_CONNECTION_NAME
from ..named_connections.workspace_routes import workspace_routes
from .contract import ACCOUNT_ID, PLATFORMS, STATUS_FAILED, STATUS_VERIFIED

NATIVE_SOURCE = "platform"  # Work's own items; every other source belongs to a pack
SHIPPED_SOURCE_TYPES = tuple(row[0] for row in SHIPPED_WORK_SOURCES)


def _foreign_alias(username, account_id):
    # A stored link whose platform no installed pack offers matches nothing, and its alias still must not match as a
    # direct username on items that may be of the absent source.
    offered = {NATIVE_SOURCE, *SHIPPED_SOURCE_TYPES, *(s.work.source_type for s in PLATFORMS.values() if s.work)}
    aliases = [value.strip().lower() for value in (username, account_id) if value and value.strip()]
    return and_(WorkItem.source_type.not_in(sorted(offered)), func.lower(func.trim(WorkItem.assignee)).in_(aliases))


def _on_host(suffix, hosted):
    url = func.lower(func.trim(func.coalesce(func.nullif(WorkItem.source_url, ""), WorkItem.source_instance)))
    on_host = or_(url.endswith(suffix), url.contains(f"{suffix}/"))
    return on_host if hosted else ~on_host


def _connection(item):
    # A sync can be rerouted without changing the item's original source_instance.
    cfg = WorkItemSyncConfig
    routed = select(cfg.connection_id).where(
        cfg.id == item.sync_config_id, cfg.project_id == item.project_id, cfg.source_type == item.source_type,
    ).correlate(item).scalar_subquery()
    return case((item.sync_config_id.is_(None), item.source_instance), else_=routed)


async def _single_source(db, workspace_id, source):
    # Check once per preference, rather than scanning the workspace for each item.
    refs = list(await db.scalars(select(_connection(WorkItem)).select_from(WorkItem).where(
        WorkItem.project_id == workspace_id, WorkItem.source_type == source,
    ).distinct().limit(2)))
    if len(refs) != 1 or not refs[0]:
        return false()
    return and_(WorkItem.project_id == workspace_id, _connection(WorkItem) == refs[0])


async def assignment_filter(db: AsyncSession, user_id: str, direct, *, preference_workspace: str | None):
    a = UserLinkedAccount
    rows = await db.execute(select(a.platform, a.username, a.account_id, a.verification_status,
                                   a.verification_json).where(a.user_id == user_id))
    matches = []
    explicit = []
    for platform, username, account_id, status, metadata in rows:
        spec = PLATFORMS.get(platform)
        if spec is None or spec.work is None:
            explicit.append(_foreign_alias(username, account_id))
            continue
        source, by_id = spec.work.source_type, spec.identifier == ACCOUNT_ID
        identifier = account_id if by_id else username
        if not identifier or not identifier.strip():
            continue
        assignee = func.trim(WorkItem.assignee)
        identity = assignee == identifier if by_id else func.lower(assignee) == identifier.lower()
        if spec.work.hosted_suffix:
            identity = and_(identity, _on_host(spec.work.hosted_suffix, spec.work.hosted))
        # A direct username identical to the linked alias must not bypass its source restriction.
        explicit.append(and_(WorkItem.source_type == source, identity))
        if status == STATUS_FAILED:
            continue
        proof = metadata if isinstance(metadata, dict) else {}
        connections = proof.get("connections")
        if status == STATUS_VERIFIED and connections:
            if (not proof.get("project_id") or proof.get("via") != spec.work.proof_tool
                    or not isinstance(connections, list)
                    or not all(isinstance(ref, str) and ref.strip() for ref in connections)):
                continue
            project = proof["project_id"]
            if preference_workspace and project != preference_workspace:
                continue
            # Connection identifiers, including "default", are local to their connector.
            connector = spec.work.connector
            routes = await workspace_routes(db, project, [connector], secrets=False)
            default = routes.default_of(connector)
            allowed = set(connections)
            if default:
                allowed.discard(DEFAULT_CONNECTION_NAME)
                if default.id in allowed:
                    allowed.add(DEFAULT_CONNECTION_NAME)
            scope = and_(WorkItem.project_id == project, _connection(WorkItem).in_(allowed))
        elif preference_workspace:
            scope = await _single_source(db, preference_workspace, source)
        else:
            continue
        matches.append(and_(WorkItem.source_type == source, scope, identity))
    return or_(and_(direct, ~or_(false(), *explicit)), *matches)
