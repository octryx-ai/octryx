"""Credential fields and deployment validation for this product."""

KEY = "confluence"
MODES = {
    "cloud_api_token": ("confluence_username", "confluence_token"),
    "basic": ("confluence_username", "confluence_password"),
    "bearer_pat": (None, "confluence_token"),
    "oidc_client_credentials": ("confluence_oidc_client_id", "confluence_oidc_client_secret"),
}
LABELS = {
    "confluence_username": "Confluence username (the account email for Atlassian Cloud)",
    "confluence_password": "Confluence password",
    "confluence_token": "Confluence API token or personal access token",
}
URL_ERROR = "confluence_cloud_url_without_wiki"


def url_problem(url: str) -> str | None:
    # A bare ``*.atlassian.net`` URL is refused, never rewritten.
    from urllib.parse import urlsplit

    parts = urlsplit(str(url or "").strip())
    host = (parts.hostname or "").lower()
    if host.endswith(".atlassian.net") and not parts.path.rstrip("/").endswith("/wiki"):
        return "Atlassian Cloud Confluence URLs end with /wiki, for example https://your-site.atlassian.net/wiki."
    return None
