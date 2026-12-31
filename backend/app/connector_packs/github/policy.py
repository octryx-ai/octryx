"""Provider activation and tool policy metadata."""

ALIASES = {"github": ("github", "github-enterprise", "github_enterprise")}

CONFIG_KEYS = {
    "github": ("github_url", "github_owner", "github_owner_type", "github_allowed_repositories", "github_repository")
}

OWNERS = {
    "list_github_repositories": "github",
    "create_github_repository": "github",
    "read_github_file": "github",
    "list_github_branches": "github",
    "create_github_branch": "github",
    "prepare_github_repository": "github",
    "commit_and_push_github_repository_branch": "github",
    "get_github_commit_checks": "github",
    "list_github_pull_request_heads": "github",
    "post_github_pull_request_review": "github",
    "list_github_pull_requests": "github",
    "get_github_pull_request": "github",
    "create_github_pull_request": "github",
    "update_github_pull_request": "github",
    "list_github_action_runs": "github",
    "list_github_issues": "github",
    "get_github_issue": "github",
    "create_github_issue": "github",
    "update_github_issue": "github",
}

WRITES = (
    "commit_and_push_github_repository_branch",
    "create_github_branch",
    "create_github_issue",
    "create_github_pull_request",
    "create_github_repository",
    "post_github_pull_request_review",
    "prepare_github_repository",
    "update_github_issue",
    "update_github_pull_request",
)

LIST_FIELDS = {"github_allowed_repositories": ()}

LABELS = {'github': 'GitHub'}

EFFECTS = {'prepare_github_repository': 'fresh_checkout'}

BREAKER_TERMS = (12, ('github',))

PUBLIC_READ = True
