"""Provider activation and tool policy metadata."""

ALIASES = {"bitbucket": ("bitbucket", "bitbucket-server", "bitbucket_server")}

CONFIG_KEYS = {
    "bitbucket": ("bitbucket_url", "bitbucket_allowed_repos", "bitbucket_project_key", "bitbucket_workspace")
}

OWNERS = {
    "list_bitbucket_repositories": "bitbucket",
    "search_bitbucket_users": "bitbucket",
    "read_bitbucket_file": "bitbucket",
    "list_bitbucket_directory": "bitbucket",
    "list_bitbucket_commits": "bitbucket",
    "list_recent_bitbucket_commits": "bitbucket",
    "get_bitbucket_commit_changes": "bitbucket",
    "prepare_bitbucket_repository": "bitbucket",
    "commit_and_push_repository_branch": "bitbucket",
    "list_bitbucket_branches": "bitbucket",
    "create_bitbucket_branch": "bitbucket",
    "list_bitbucket_pull_requests": "bitbucket",
    "get_bitbucket_pull_request": "bitbucket",
    "create_bitbucket_pull_request": "bitbucket",
    "list_bitbucket_pull_request_heads": "bitbucket",
    "post_bitbucket_pull_request_review": "bitbucket",
    "add_bitbucket_pull_request_comment": "bitbucket",
    "get_bitbucket_build_statuses": "bitbucket",
    "update_bitbucket_pull_request": "bitbucket",
    "get_bitbucket_diff": "bitbucket",
}

WRITES = (
    "add_bitbucket_pull_request_comment",
    "commit_and_push_repository_branch",
    "create_bitbucket_branch",
    "create_bitbucket_pull_request",
    "post_bitbucket_pull_request_review",
    "prepare_bitbucket_repository",
    "update_bitbucket_pull_request",
)

SUMMARY_TOOLS = {"bitbucket": ("list_recent_bitbucket_commits",)}

SATISFIES = {"bitbucket": ("list_recent_bitbucket_commits",)}

SUMMARY_DOMAINS = {
    "list_recent_bitbucket_commits": ("bitbucket",),
    "list_bitbucket_repositories": ("bitbucket",),
    "list_bitbucket_commits": ("bitbucket",),
    "get_bitbucket_commit_changes": ("bitbucket",),
    "list_bitbucket_pull_requests": ("bitbucket",),
    "get_bitbucket_pull_request": ("bitbucket",),
    "get_bitbucket_diff": ("bitbucket",),
}

LIST_FIELDS = {"bitbucket_allowed_repos": ("project_key", "repo_slug")}

LABELS = {'bitbucket': 'Bitbucket'}

EFFECTS = {'prepare_bitbucket_repository': 'fresh_checkout'}

CHANGE_ONLY = {'prepare_bitbucket_repository': True, 'commit_and_push_repository_branch': True}

BREAKER_TERMS = (2, ('bitbucket',))

DELIVERY_TOOLS = ("commit_and_push_repository_branch", "create_bitbucket_pull_request")
