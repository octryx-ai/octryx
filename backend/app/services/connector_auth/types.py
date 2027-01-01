"""Credential types for installed products using the shared authentication protocol."""

from typing import Literal

AtlassianProduct = str
AtlassianAuthMode = Literal["cloud_api_token", "basic", "bearer_pat", "oidc_client_credentials"]
AtlassianScheme = Literal["basic", "bearer", "oidc"]
