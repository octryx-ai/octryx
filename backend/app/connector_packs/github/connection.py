"""GitHub: named connections per instance or technical user, bound to repositories or owners."""

from __future__ import annotations

from app.services.named_connections.descriptor import (
    CASE_LOWER,
    UNSCOPED_SINGLE,
    Allowlist,
    Binding,
    ConnectorDescriptor,
    Field,
    require_fields,
)
from app.services.named_connections.repository_unit import (
    SEGMENT,
    SHARED_CI_TOOLS,
    repositories_only,
    text,
    token_guard,
)


def _repository_keys(tool_name: str, params: dict) -> tuple[str, ...]:
    repository = text(params.get("repository") or params.get("repo"))
    owner = text(params.get("owner"))
    if "/" in repository:
        return (repository,)
    if owner and repository:
        return (f"{owner}/{repository}",)
    return (owner,) if owner else ()


def _complete(config: dict) -> None:
    require_fields(config, "github_token")


DESCRIPTOR = ConnectorDescriptor(
    connector="github",
    binding=Binding("repository or owner", "Repositories or owners", rf"{SEGMENT}(/{SEGMENT})?", CASE_LOWER,
                    "owner, owner/repo", hierarchical=True),
    fields=(
        Field("github_url", "GitHub API URL (empty: github.com)", kind="url",
              placeholder="https://github.example.com/api/v3"),
        Field("github_owner", "Default owner"),
        Field("github_owner_type", "Owner type", kind="select", options=("org", "user")),
        Field("github_token", "Token", kind="secret", required=True),
    ),
    usable_field="github_url",
    default_usable_fields=("github_token", "github_token_secret_ref", "github_owner"),
    request_keys=_repository_keys,
    allowlist=Allowlist("github_allowed_repositories", narrow=repositories_only),
    unscoped=UNSCOPED_SINGLE,
    named_drops=("github_clone_base_url", "github_web_url"),
    tool_names=frozenset({
        "read_github_file", "list_github_branches", "create_github_branch", "prepare_github_repository",
        "commit_and_push_github_repository_branch", "get_github_pull_request", "create_github_pull_request",
        "update_github_pull_request", "list_github_issues", "get_github_issue", "create_github_issue",
        "update_github_issue", "list_github_pull_request_heads", "post_github_pull_request_review",
        "get_github_commit_checks",
    }),
    shared_tools=SHARED_CI_TOOLS,
    complete=_complete,
    runtime_guard=token_guard(None, "github_token"),
)

__all__ = ["DESCRIPTOR"]
