"""The alert formats: the neutral ones here, each provider's own in its package (``<key>_source``)."""

from app.connector_registry import provider_paths

__path__.extend(provider_paths(__name__))
