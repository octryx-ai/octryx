"""Resolve an archive's repository identity through its active workspace binding, never a display name."""

from sqlalchemy import select

from app.models import KnowledgeSourceConnector
from app.services.repository_identity import SNAPSHOT_PROVIDER, central_source_id
from app.services.repository_remote import RemoteRefusedError, parse_remote


def _origin(value):
    try:
        return parse_remote(value).url
    except (RemoteRefusedError, ValueError, TypeError):
        return ""


async def repository_origins(db, workspace, repositories, *, connections=None):
    origins = {}
    bound = {}
    for repo in repositories:
        if repo.provider != SNAPSHOT_PROVIDER:
            origins[repo.id] = (repo.remote_url or "", repo.provider or "")
            continue
        config = repo.config_json
        if not isinstance(config, dict) or not isinstance(config.get("central_source"), dict):
            continue
        connector = central_source_id(config)
        if connector:
            bound[repo.id] = (connector, repo.remote_url)
    if not bound:
        return origins
    source = KnowledgeSourceConnector
    rows = await db.execute(select(source.id, source.connection_id, source.scope["remote"].as_string()).where(
        source.project_id == workspace, source.kind == "git_repository", source.state == "active",
        source.id.in_({connector for connector, _ in bound.values()}),
    ))
    registered = {key: (_origin(remote), connection) for key, connection, remote in rows}
    for repo_id, (connector, cached) in bound.items():
        url, connection = registered.get(connector, ("", None))
        if url and (not cached or _origin(cached) == url):
            origins[repo_id] = (url, SNAPSHOT_PROVIDER)
            if connections is not None and connection:
                connections[repo_id] = connection
    return origins
