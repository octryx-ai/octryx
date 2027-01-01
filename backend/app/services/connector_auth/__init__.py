"""Shared credential contracts and installed provider implementations."""

from app.connector_registry import provider_paths

__path__.extend(provider_paths(__name__))
