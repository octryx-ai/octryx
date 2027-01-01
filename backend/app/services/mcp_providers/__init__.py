"""What the installed providers add to the Knowledge MCP; each provider's modules live in its own package."""

from app.connector_registry import provider_paths

__path__ = [*__path__, *provider_paths(__name__)]
