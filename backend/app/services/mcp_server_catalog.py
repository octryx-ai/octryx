"""Server presets shared by administration, connection management and tool dispatch."""

from copy import deepcopy
from typing import Any

from .provider_contributions import contributions

# Only servers the platform can reach from its API pod: remote (streamable HTTP / SSE). No stdio presets: the API
# image ships no Node, uv or Docker, and Docker in a pod is not an option. A stdio server can still be configured
# where its executable is installed (``client.resolve_stdio_command``). A provider's own server is a preset only while
# the provider is installed.
_PRESETS = {
    "context7": {
        "slug": "context7",
        "name": "Context7",
        "vendor": "Upstash",
        "description": "Up-to-date library and framework documentation via the official Context7 MCP server.",
        "source_url": "https://github.com/upstash/context7#installation",
        "transport": "streamable-http",
        "command": "",
        "args": [],
        "url": "https://mcp.context7.com/mcp",
        "auto_start": True,
        "default_name": "context7",
        "fields": [
            {
                "name": "context7_api_key",
                "label": "Context7 API key",
                "type": "password",
                "required": True,
                "placeholder": "Required for the remote Context7 MCP service",
                "header": "CONTEXT7_API_KEY",
                "header_aliases": ["Context7-API-Key"],
            }
        ],
    },
    **{slug: preset for presets in contributions("app.services.mcp_providers", "presets").values()
       for slug, preset in presets.items()},
}


def server_catalog() -> dict[str, dict[str, Any]]:
    # Registrations can mutate nested fields without changing later calls.
    return deepcopy(_PRESETS)
