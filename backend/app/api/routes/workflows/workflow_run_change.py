"""The change a workflow run made: the repositories it can be shown for, and the change in the named ones."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ....db import get_db
from ....models import User
from ....services.api_key.key_scopes import key_grants
from ....services.auth import get_current_user
from ....services.workflow_runs.change_view import change_view, change_view_repositories
from ....services.workflow_runs.records import WorkflowRunError
from ._workflow_run_http import _http

router = APIRouter()
SOURCE_SCOPE = "source_control:read"


async def _source_reader(request: Request, response: Response, user: User = Depends(get_current_user)) -> User:
    response.headers["Cache-Control"] = "private, no-store"
    # The route table asks a key for ``workflow:read`` only; a change also shows source code.
    is_key = getattr(request.state, "api_key_id", None) is not None
    if is_key and not key_grants(request.state.api_key_scopes, SOURCE_SCOPE):
        raise HTTPException(403, {"state": "denied", "code": "scope_missing", "required_scope": SOURCE_SCOPE,
                                  "message": f"The API key lacks the scope {SOURCE_SCOPE}."})
    return user


@router.get("/{run_id}/change/repositories")
async def list_run_change_repositories(
    run_id: str, user: User = Depends(_source_reader), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await change_view_repositories(db, run_id, user)
    except WorkflowRunError as error:
        raise _http(error) from error


@router.get("/{run_id}/change")
async def get_run_change(
    run_id: str,
    repository_ids: Annotated[list[str], Query()],
    expected_revision: Annotated[str | None, Query(max_length=71)] = None,
    user: User = Depends(_source_reader),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await change_view(db, run_id, user, repository_ids=repository_ids, expected_revision=expected_revision)
    except WorkflowRunError as error:
        raise _http(error) from error
