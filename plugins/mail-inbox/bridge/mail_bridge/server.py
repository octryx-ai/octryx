"""The bridge's MCP endpoint: one read-only tool, source_list_items, answered in the source contract's JSON."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

import anyio
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from .config import Config
from .items import Mail, item

SOURCE = "inbox"
MAX_ITEMS = 200
_RELATIVE = re.compile(r"^-(\d{1,5})([mhd])$")
_MINUTES = {"m": 1, "h": 60, "d": 1440}


class Reader(Protocol):
    def since(self, minutes: int | None, limit: int) -> list[Mail]: ...


def _minutes(since: Any) -> int | None:
    found = _RELATIVE.match(str(since or "").strip())
    return int(found.group(1)) * _MINUTES[found.group(2)] if found else None


def list_items(config: Config, reader: Reader, source: str, query: dict[str, Any] | None) -> dict[str, Any]:
    if source != SOURCE:
        return {"items": [], "next_cursor": None, "error": f"unknown source '{source}'"}
    query = dict(query or {})
    limit = max(1, min(int(query.get("limit") or MAX_ITEMS), MAX_ITEMS))
    text = str(query.get("text") or "").strip().lower()
    found = [item(mail, mailbox=config.mailbox, organizations=config.organizations, link_template=config.link_template)
             for mail in reader.since(_minutes(query.get("since")) or 1440, limit)]
    return {"items": [entry for entry in found if not text or text in entry["title"].lower()], "next_cursor": None}


def build(config: Config, reader: Reader, *, hosts: list[str]) -> FastMCP:
    server = FastMCP("mail-bridge", stateless_http=True, json_response=True,
                     transport_security=TransportSecuritySettings(allowed_hosts=hosts))

    @server.tool(name="source_list_items", description="The shared mailbox's mail as source items (read only).")
    async def source_list_items(source: str, query: dict[str, Any] | None = None) -> str:
        # The mailbox is read with blocking calls: off the event loop, so one slow server holds up nobody else.
        return json.dumps(await anyio.to_thread.run_sync(list_items, config, reader, source, query))

    return server


__all__ = ["SOURCE", "build", "list_items"]
