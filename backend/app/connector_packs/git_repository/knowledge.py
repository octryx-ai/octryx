from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, SecretStr

from app.services.knowledge.ledger.errors import InvalidEvidenceRequestError
from app.services.knowledge.sources.sync.contract import SourceConnector
from app.services.knowledge.sources.sync.git_config import (
    ACCESS_MODE,
    FETCH_LOCAL_SNAPSHOT,
    MAX_MAX_FILE_BYTES,
    MIN_MAX_FILE_BYTES,
    validate_access_mode,
    validate_git_scope,
)
from app.services.knowledge.sources.sync.git_run import git_connector, record_git_run
from app.services.knowledge.sources.sync.provider_contract import (
    CONNECTION_ID,
    BuildRequest,
    BuiltInFields,
    ConnectorKind,
    ScopeFields,
)
from app.services.repository_hosts import GIT_HOSTS

_REPOSITORY_FIELDS = (
    "fetch_mode", "repository_url", "ref", "include_globs", "exclude_globs", "max_files", "max_file_bytes",
)


def _git(request: BuildRequest) -> SourceConnector:
    connection = request.connection  # the named connection passed through, as the egress table test requires
    return git_connector(request.row, transport=request.transport, connection=connection)


def _linked_connection(raw: object) -> str | None:
    if raw is None or raw == "":
        return None
    if type(raw) is not str or not CONNECTION_ID.fullmatch(raw) or raw == "default":
        raise InvalidEvidenceRequestError()
    return raw


def _configure(fields: BuiltInFields) -> ScopeFields:
    repository = {name: fields.get(name) for name in _REPOSITORY_FIELDS}
    if all(value is None for value in repository.values()):
        raise InvalidEvidenceRequestError()
    access_mode = fields.get("access_mode")
    linked = _linked_connection(fields.connection_id)
    if linked is None:
        if access_mode is not None:
            raise InvalidEvidenceRequestError()  # an access mode is what agents may do through a connection
        return ScopeFields(validate_git_scope(**repository))
    # Validated with the connection's host at save (``service.configure_connector``): it may be Data Center.
    repository["access_mode"] = None if access_mode is None else validate_access_mode(access_mode)
    return ScopeFields({}, connection_id=linked, linked=repository)


async def _resolve(db: Any, project_id: str, scope: dict) -> Any:
    from app.services.knowledge.sources.sync.git_cloud import git_repository_connection

    return await git_repository_connection(db, project_id, scope)


async def _linked(db: Any, project_id: str, scope: dict, connection_id: str) -> Any:
    from app.services.knowledge.sources.sync.git_bitbucket import linked_git_connection

    return await linked_git_connection(db, project_id, scope, connection_id)


def _within(scope: dict, connection: Any) -> bool:
    if scope.get("fetch_mode") == FETCH_LOCAL_SNAPSHOT:
        return True
    base = getattr(connection, "base_url", None)
    if base:  # a Data Center repository: on its linked connection's own URL only
        return str(scope.get("remote") or "").startswith(f"{base}/")
    return str(scope.get("remote") or "").startswith(tuple(f"https://{host}/" for host in GIT_HOSTS))


async def _describe(db: Any, row: Any) -> dict:
    from app.services.knowledge.sources.repository_git_token import git_token_state
    from app.services.knowledge.sources.repository_snapshot.labels import display_label
    from app.services.knowledge.sources.sync.git_autolink import describe_candidates, git_connection_candidates

    scope = dict(row.scope or {})
    described = {
        # "<name> (<version>, <short commit>)" for the source list.
        "display_label": display_label(scope),
        # The linked connection (ids only) and what agents may do on the repository through it.
        "connection_id": row.connection_id,
        "access_mode": scope.get(ACCESS_MODE),
        # Whether the repository has its own Git token, when and by whom; never the token.
        "git_token": await git_token_state(db, row.project_id, row.scope),
    }
    if not row.connection_id:
        # The connections a picker offers for this unlinked repository (id, name, type; ``git_autolink.py``).
        candidates = await git_connection_candidates(db, row.project_id, row.scope)
        described["connection_candidates"] = describe_candidates(candidates)
    return described


def _routes() -> Any:
    from app.connector_packs.git_repository.routes import router

    return router


KIND = ConnectorKind(
    "git_repository",
    _git,
    after_run=record_git_run,
    fields={
        # A local_snapshot connector is created by its upload, never here.
        "fetch_mode": (Literal["remote_git"] | None, None),
        "repository_url": (str | None, Field(default=None, max_length=300)),
        "ref": (str | None, Field(default=None, max_length=100)),
        "include_globs": (list[str] | None, Field(default=None, max_length=20)),
        "exclude_globs": (list[str] | None, Field(default=None, max_length=20)),
        "max_files": (int | None, Field(default=None, ge=1, le=5000)),
        "max_file_bytes": (int | None, Field(default=None, ge=MIN_MAX_FILE_BYTES, le=MAX_MAX_FILE_BYTES)),
        # What agents may do on a linked repository (default read_only; omitted on a re-save: unchanged).
        "access_mode": (Literal["read_only", "read_write"] | None, None),
        # No length constraint, so a refusal never echoes the token (422 input); excluded from
        # model_dump(), so it never reaches the configuration or its audit.
        "git_token": (SecretStr | None, Field(default=None, exclude=True)),
    },
    configure=_configure,
    resolve=_resolve,
    linked=_linked,
    within=_within,
    describe=_describe,
    connector_routes=_routes,
)
