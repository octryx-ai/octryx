"""External platform connector tools, one module per platform."""

from app.connector_registry import provider_paths

__path__.extend(provider_paths(__name__))
