"""Credential fields and deployment validation for this product."""

KEY = "jira"
MODES = {
    "cloud_api_token": ("jira_email", "jira_token"),
    "basic": ("jira_username", "jira_password"),
    "bearer_pat": (None, "jira_token"),
    "oidc_client_credentials": ("jira_oidc_client_id", "jira_oidc_client_secret"),
}
LABELS = {
    "jira_email": "Jira account email",
    "jira_username": "Jira username",
    "jira_password": "Jira password",
    "jira_token": "Jira API token or personal access token",
}
URL_ERROR = "jira_cloud_url_with_path"


def url_problem(url: str) -> str | None:
    # The browser address ``.../jira`` is refused, never rewritten: it can test ok while every search answers 404.
    from urllib.parse import urlsplit

    parts = urlsplit(str(url or "").strip())
    host = (parts.hostname or "").lower()
    if host.endswith(".atlassian.net") and parts.path.strip("/"):
        return "Atlassian Cloud Jira URLs are the site root, for example https://your-site.atlassian.net (no /jira)."
    return None
