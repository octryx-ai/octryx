"""Credential fields and deployment validation for this product."""

KEY = "bitbucket"
MODES = {
    "basic": ("bitbucket_username", "bitbucket_password"),
    "bearer_pat": (None, "bitbucket_token"),
    "oidc_client_credentials": ("bitbucket_oidc_client_id", "bitbucket_oidc_client_secret"),
    "cloud_api_token": ("bitbucket_username", "bitbucket_token"),
}
LABELS = {
    "bitbucket_username": "Bitbucket username",
    "bitbucket_password": "Bitbucket password",
    "bitbucket_token": "Bitbucket HTTP access token or API token",
}
