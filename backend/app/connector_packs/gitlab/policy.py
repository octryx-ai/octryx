"""Provider activation and tool policy metadata."""

ALIASES = {"gitlab": ("gitlab", "gitlab-enterprise", "gitlab_enterprise")}

CONFIG_KEYS = {"gitlab": ("gitlab_url", "gitlab_project", "gitlab_project_path", "gitlab_allowed_projects")}

OWNERS = {
    "list_gitlab_projects": "gitlab",
    "read_gitlab_file": "gitlab",
    "list_gitlab_branches": "gitlab",
    "create_gitlab_branch": "gitlab",
    "prepare_gitlab_repository": "gitlab",
    "commit_and_push_gitlab_repository_branch": "gitlab",
    "list_gitlab_merge_requests": "gitlab",
    "get_gitlab_merge_request": "gitlab",
    "create_gitlab_merge_request": "gitlab",
    "update_gitlab_merge_request": "gitlab",
    "list_gitlab_pipelines": "gitlab",
    "get_gitlab_commit_checks": "gitlab",
    "list_gitlab_merge_request_heads": "gitlab",
    "post_gitlab_merge_request_review": "gitlab",
}

WRITES = (
    "commit_and_push_gitlab_repository_branch",
    "create_gitlab_branch",
    "create_gitlab_merge_request",
    "post_gitlab_merge_request_review",
    "prepare_gitlab_repository",
    "update_gitlab_merge_request",
)

LIST_FIELDS = {"gitlab_allowed_projects": ()}

LABELS = {'gitlab': 'GitLab'}

EFFECTS = {'prepare_gitlab_repository': 'fresh_checkout'}

BREAKER_TERMS = (13, ('gitlab',))
