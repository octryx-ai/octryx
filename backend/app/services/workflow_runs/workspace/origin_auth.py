"""The Git credential a server working copy's ``origin`` is fetched with."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from .. import safe_git

logger = logging.getLogger(__name__)


async def origin_git_env(db: AsyncSession, run: WorkflowRun, root: Path | str) -> dict[str, str] | None:
    from ...git_credentials.bitbucket import git_fetch_environment
    from ...named_connections.tool_routing import routed_execute
    from ...repository_identity import parse_repository
    from ..platform.dispatch import tool_context
    from ..platform.repo_ref import TOOLS

    ref = parse_repository(run.repository)
    if ref is None or ref.provider != "bitbucket":
        return None
    code, url, _err = await safe_git.git(root, "remote", "get-url", "origin")
    url = url.strip()
    if code != 0 or not url.lower().startswith(("https://", "http://")):
        return None
    async def execute(_params: dict[str, Any], routed: Any) -> dict[str, Any]:
        env = await git_fetch_environment(routed, url)
        return {"env": env} if env is not None else {"error": "no_git_credential"}

    try:
        context = await tool_context(db, run, "change", workspace_root=str(root))
        out = await routed_execute(TOOLS["bitbucket"]["prepare"], ref.args(), context, execute)
    except Exception:  # a secret store or route failure: the fetch runs and says why it failed
        logger.warning("Server prepare could not resolve the Git credential: run=%s", run.id)
        return None
    env = out.get("env") if isinstance(out, dict) else None
    if not isinstance(env, dict):
        logger.info("Server prepare fetches without a Git credential: run=%s (no usable Bitbucket connection)", run.id)
        return None
    return env


__all__ = ["origin_git_env"]
