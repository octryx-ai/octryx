"""The GitHub tools behind a run's source-control steps."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

REPOSITORY_FORM = "github:<owner>/<repo>"
TOOLS = {"branch": "create_github_branch", "prepare": "prepare_github_repository",
         "push": "commit_and_push_github_repository_branch", "pr": "create_github_pull_request",
         "get_pr": "get_github_pull_request"}


async def opened_before(dispatch: Callable[..., Awaitable[Any]], db: Any, run: Any, ref: Any,
                        refused: Any) -> dict[str, Any] | None:
    # The branch's open pull request when creating it was refused because it exists.
    # A restart between the create call and the commit makes the retry create again, and GitHub then answers 422.
    if "already exists" not in f"{refused.reason} {refused.result}".lower():
        return None
    owner = ref.path.split("/", 1)[0]
    listed = await dispatch(db, run, "list_github_pull_requests", {
        **ref.args(), "state": "open", "head": f"{owner}:{run.branch}"}, capability_class="read_only")
    if not listed.ok:
        return None
    found = [item for item in listed.result.get("pull_requests") or []
             if isinstance(item, dict) and item.get("head_ref") in (run.branch, None) and item.get("number")]
    if len(found) != 1:
        return None
    return {"status": "adopted", "number": found[0]["number"], "html_url": found[0].get("html_url") or ""}


__all__ = ["REPOSITORY_FORM", "TOOLS", "opened_before"]
