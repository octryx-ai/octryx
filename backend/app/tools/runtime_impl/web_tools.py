"""The governed web tools other surfaces may run (Knowledge MCP). Both apply the Workspace's source registry themselves;
the caller authorizes the Workspace first. Shell and batch tools are not offered here."""

from ._runtime_bash_web import WebFetchTool
from ._runtime_web_search_tools import WebSearchTool

__all__ = ["WebFetchTool", "WebSearchTool"]
