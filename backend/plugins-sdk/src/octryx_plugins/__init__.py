"""Public contracts for Octryx plugin packages and event publishers."""

from .base import BasePlugin, ChannelPlugin, PluginMetadata, PluginToolDefinition
from .delivery import event_headers, prepare_event
from .events import PluginEvent, PluginEventRefusedError, parse_event_body, validate_event
from .events_version import accepted_versions
from .lifecycle import contribution_changes
from .manifest import API_VERSION, Manifest, ManifestError, McpServer
from .manifest_parse import parse_manifest

__all__ = [
    "BasePlugin", "ChannelPlugin", "PluginMetadata", "PluginToolDefinition",
    "API_VERSION", "Manifest", "ManifestError", "McpServer", "PluginEvent", "PluginEventRefusedError",
    "accepted_versions", "contribution_changes", "event_headers", "parse_event_body", "parse_manifest",
    "prepare_event", "validate_event",
]
