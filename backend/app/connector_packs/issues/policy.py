"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {
    "sonarqube_linear_issues": ("issues_provider", "linear_api_key", "linear_url", "sonarqube_url", "sonarqube_token")
}

MEMBERS = {"sonarqube_linear_issues": ("sonarqube", "linear")}

OWNERS = {"list_issues": "sonarqube_linear_issues"}

SHARED_TOOLS = ("list_issues",)
