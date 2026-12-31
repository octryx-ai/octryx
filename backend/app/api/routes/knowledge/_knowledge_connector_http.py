"""Request bodies, fixed refusals and lookups of the Workspace Knowledge connector routes."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal

from fastapi import HTTPException
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, create_model

from app.services.knowledge.sources.sync.scope_errors import (
    InvalidPageTreeError,
    InvalidReleaseConfigError,
    InvalidRestSourceError,
)

from ....models.project.knowledge_source_sync import storable_kind
from ....services.knowledge.access.authorization import (
    WORKSPACE_WRITE_FORBIDDEN_DETAIL,
    AuthorizedWorkspace,
    WorkspaceWriteForbiddenError,
    authorize_workspace,
)
from ....services.knowledge.ledger.errors import EvidenceLedgerError
from ....services.knowledge.sources.sync.git_autolink import ConnectionChoiceRequiredError
from ....services.knowledge.sources.sync.kinds import KINDS, ConnectorKind
from ....services.knowledge.sources.sync.service import get_connector
from ._knowledge_evidence_http import evidence_http_error


class _SharedConfigBody(BaseModel):
    # An unknown field is kept so ``validate_config`` refuses it without echoing its value, and never ignores it.
    model_config = ConfigDict(extra="allow", json_schema_extra={"additionalProperties": False})

    # Read only with this named connection; unset: each scope item uses the connection that binds it.
    connection_id: str | None = Field(default=None, max_length=36)
    # Off by default; scheduled runs also need the Instance switch and act as the saving author.
    schedule_enabled: bool | None = None
    schedule_interval_minutes: int | None = Field(default=None, ge=15, le=10080)
    products: list[str] | None = Field(default=None, max_length=8)
    version: str | None = Field(default=None, max_length=40)
    max_items_per_run: int | None = Field(default=None, ge=1, le=500)
    state: Literal["active", "paused"] | None = None


def _no_kind(_value: str) -> str:
    raise ValueError("No Knowledge source provider is installed.")


def connector_config_body(kinds: Mapping[str, ConnectorKind]) -> type[_SharedConfigBody]:
    # The request body with the installed kinds and their own fields only.
    own: dict[str, Any] = {}
    for key, entry in kinds.items():
        if not storable_kind(key) or entry.kind != key:
            raise ValueError(f"Invalid Knowledge source kind {key!r}")
        for name, declared in entry.fields.items():
            if name in own or name == "kind" or name in _SharedConfigBody.model_fields:
                raise ValueError(f"Duplicate Knowledge source field {name}")
            own[name] = declared
    names = tuple(sorted(kinds))
    kind_type: Any = Literal[names] if names else Annotated[str, AfterValidator(_no_kind)]
    return create_model("ConnectorConfigBody", __base__=_SharedConfigBody, kind=(kind_type, ...), **own)


ConnectorConfigBody = connector_config_body(KINDS)


def submitted_config(body: _SharedConfigBody) -> dict[str, Any]:
    return body.model_dump(exclude={"connector_key"})  # the key is the path's, never the body's


def secret_value(value: SecretStr | None) -> str | None:
    return None if value is None else value.get_secret_value()


def source_refusal(reason: str) -> HTTPException:
    return HTTPException(status_code=409, detail={"state": "refused", "reason": reason})


def invalid_source_field(error: InvalidPageTreeError | InvalidRestSourceError) -> HTTPException:
    return HTTPException(status_code=422, detail={"state": "invalid_request", "reason": error.code,
                                                  "field": error.field})


def _choice_required(error: ConnectionChoiceRequiredError) -> HTTPException:
    return HTTPException(status_code=422, detail={"state": "invalid_request", "reason": error.reason,
                                                  "field": "connection_id", "candidates": error.candidates})


def release_config_refusal(error: InvalidReleaseConfigError) -> HTTPException:
    return HTTPException(
        status_code=400, detail={"state": "invalid_request", "reason": error.code, "field": error.field}
    )


async def authorize_source(db, user, workspace_id: str, *, author: bool) -> AuthorizedWorkspace:
    try:
        return await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=author)
    except WorkspaceWriteForbiddenError:
        raise HTTPException(status_code=403, detail=WORKSPACE_WRITE_FORBIDDEN_DETAIL) from None
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None


async def require_connector(db, authorized: AuthorizedWorkspace, connector_key: str):
    try:
        return await get_connector(db, authorized, connector_key)
    except EvidenceLedgerError:
        raise HTTPException(status_code=404, detail="Knowledge connector not found.") from None
