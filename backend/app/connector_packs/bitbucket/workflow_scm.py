"""The Bitbucket tools behind a run's source-control steps."""

REPOSITORY_FORM = "bitbucket:<key>/<slug>"
TOOLS = {"branch": "create_bitbucket_branch", "prepare": "prepare_bitbucket_repository",
         "push": "commit_and_push_repository_branch", "pr": "create_bitbucket_pull_request",
         "get_pr": "get_bitbucket_pull_request"}
# A comment can be looked up after a lost reply (``pr_comments`` in ``workflow_rules``).
COMMENT_TOOLS = {"read": "list_bitbucket_pull_request_heads", "write": "add_bitbucket_pull_request_comment"}

__all__ = ["COMMENT_TOOLS", "REPOSITORY_FORM", "TOOLS"]
