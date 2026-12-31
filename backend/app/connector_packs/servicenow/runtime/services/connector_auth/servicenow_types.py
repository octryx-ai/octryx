"""Credential types for the service desk client."""

from typing import Literal

ServiceNowAuthMode = Literal["oidc_client_credentials", "bearer_token", "basic", "oauth_password"]
ServiceNowScheme = Literal["oidc", "oauth_password", "bearer", "basic"]
