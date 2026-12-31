"""Platform actions of workflow runs: deterministic server-side steps on named connections."""

from app.connector_registry import provider_paths

__path__.extend(provider_paths(__name__))
