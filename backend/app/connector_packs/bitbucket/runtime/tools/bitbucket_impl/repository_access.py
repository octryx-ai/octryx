"""Which repository a Bitbucket connection may serve."""

from __future__ import annotations

from ..connectors.repository_access import (
    CONNECTION_NOT_CONFIGURED,
    REPOSITORY_NOT_ALLOWED,
    AccessRefusal,
)
from ..context import ToolContext
from ._bitbucket_cloud import cloud_context
from ._bitbucket_internal_core import _bitbucket_base_url, _is_repo_allowed


def bitbucket_access_refusal(context: ToolContext, *, project: str, repository: str) -> AccessRefusal | None:
    if not cloud_context(context) and not _bitbucket_base_url(context):
        return AccessRefusal(CONNECTION_NOT_CONFIGURED, "The Bitbucket connection has no URL.")
    if not _is_repo_allowed(context, project, repository):
        return AccessRefusal(REPOSITORY_NOT_ALLOWED, f"{project}/{repository} is not allowed on the connection.")
    return None


__all__ = ["bitbucket_access_refusal"]
