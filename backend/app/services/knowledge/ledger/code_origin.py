"""Attach code provenance by Workspace, source and exact revision. File names are not identities."""

from typing import TypedDict

from sqlalchemy import and_

from ....models.project.knowledge_code_files import KnowledgeCodeFile
from ....models.project.knowledge_evidence import KnowledgeSourceRevision
from ....models.runtime.code_intelligence import CodeRepository


class CodeOrigin(TypedDict):
    connector_id: str
    repository_id: str | None
    path: str
    commit: str
    last_seen_commit: str
    blob_sha: str
    last_indexed_commit: str | None


def with_code_origin(statement, project_id):
    file, revision, repo = KnowledgeCodeFile, KnowledgeSourceRevision, CodeRepository
    return (
        statement.add_columns(
            file.connector_id, file.path, file.commit_sha, file.last_seen_commit, file.blob_sha,
            repo.id.label("repository_id"), repo.last_indexed_commit,
        )
        .outerjoin(file, and_(
            file.project_id == project_id, file.source_id == revision.source_id, file.revision_id == revision.id,
        ))
        .outerjoin(repo, and_(
            repo.project_id == project_id, repo.is_active.is_(True),
            repo.config_json["central_source"]["connector_id"].as_string() == file.connector_id,
        ))
    )


def origin_of(row) -> CodeOrigin | None:
    if not row.connector_id:
        return None
    return {
        "connector_id": row.connector_id, "repository_id": row.repository_id, "path": row.path,
        "commit": row.commit_sha, "last_seen_commit": row.last_seen_commit, "blob_sha": row.blob_sha,
        "last_indexed_commit": row.last_indexed_commit,
    }
