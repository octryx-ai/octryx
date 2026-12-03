"""A real MCP server over stdio and streamable HTTP. Fakes let ``initialize()`` answer on an unentered
session; the SDK starts its receive loop in ``__aenter__``, so only a real server proves the client."""

from __future__ import annotations

import asyncio
import logging
import socket
import sys
import textwrap
from pathlib import Path

import pytest

import app.plugins.mcp.client as mcp_client
from app.plugins.mcp.client import MCPClientManager, resolve_stdio_command
from app.plugins.mcp.models import MCPServerConfig, TransportType

ECHO_SERVER = textwrap.dedent(
    '''
    from mcp.server.fastmcp import FastMCP

    app = FastMCP("echo")


    @app.tool()
    def echo(text: str) -> str:
        """Echo the text back."""
        return text


    if __name__ == "__main__":
        app.run()
    '''
)


def _echo_app():
    from mcp.server.fastmcp import FastMCP

    app = FastMCP("echo")

    @app.tool()
    def echo(text: str) -> str:
        return text

    return app


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def _call_echo(manager: MCPClientManager, config: MCPServerConfig) -> dict:
    manager.register_server(config)
    assert await manager.connect(config.name) is True
    assert [tool.name for tool in manager.get_tools(config.name)] == ["echo"]
    result = await manager.call_tool(config.name, "echo", {"text": "hi"})
    assert await manager.disconnect(config.name) is True
    return result


@pytest.mark.asyncio
async def test_stdio_server_connects_answers_and_stops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = tmp_path / "echo_server.py"
    script.write_text(ECHO_SERVER)
    interpreter_dir = str(Path(sys.executable).parent) + "/"
    monkeypatch.setattr(mcp_client, "STDIO_ALLOWED_PREFIXES", (interpreter_dir,))
    # The echo server is a fresh interpreter that imports FastMCP (pydantic, starlette) before it answers. Under a
    # full parallel suite that start can outlast the product's 30 s connect allowance, while alone it takes about a
    # second. This test is about connecting and answering, so it gives the start more room.
    monkeypatch.setattr(mcp_client, "MCP_HTTP_CONNECT_TIMEOUT_SECONDS", 300.0)

    result = await _call_echo(
        MCPClientManager(),
        MCPServerConfig(name="echo", transport=TransportType.STDIO, command=sys.executable, args=[str(script)]),
    )
    assert result == {"success": True, "content": [{"type": "text", "text": "hi"}]}


@pytest.mark.asyncio
async def test_streamable_http_server_connects_answers_and_stops() -> None:
    import uvicorn

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(_echo_app().streamable_http_app(), host="127.0.0.1", port=port,
                                           log_level="warning"))
    serving = asyncio.create_task(server.serve())
    try:
        for _ in range(100):
            if server.started:
                break
            await asyncio.sleep(0.05)
        result = await _call_echo(
            MCPClientManager(),
            MCPServerConfig(name="echo", command="", transport=TransportType.STREAMABLE_HTTP,
                            url=f"http://127.0.0.1:{port}/mcp"),
        )
    finally:
        server.should_exit = True
        await serving
    assert result == {"success": True, "content": [{"type": "text", "text": "hi"}]}


def test_a_bare_command_is_looked_up_on_path_and_must_live_in_an_allowed_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mcp_client.shutil, "which", lambda name: "/usr/local/bin/npx" if name == "npx" else None)
    monkeypatch.setattr(mcp_client.os, "access", lambda path, mode: True)
    assert resolve_stdio_command("npx") == "/usr/local/bin/npx"
    assert resolve_stdio_command("uvx") is None  # not installed
    assert resolve_stdio_command("/opt/tools/server") is None  # outside the allowed directories
    assert resolve_stdio_command("") is None


def _silent_on_tool_calls(inner):
    # Answers tools/call with an SSE stream that ends without a result, the shape that left a call waiting forever.
    async def app(scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            await inner(scope, receive, send)
            return
        body, more = b"", True
        while more:
            message = await receive()
            body, more = body + message.get("body", b""), message.get("more_body", False)
        if b'"tools/call"' in body:
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"text/event-stream")]})
            await send({"type": "http.response.body", "body": b""})
            return
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        await inner(scope, replay, send)

    return app


@pytest.mark.asyncio
async def test_a_tool_call_the_server_never_answers_ends_with_a_named_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    import uvicorn
    from sse_starlette.sse import AppStatus

    from app.plugins.mcp.session_runner import TOOL_CALL_TIMEOUT_ENV

    monkeypatch.setattr(AppStatus, "should_exit", False)  # process-wide; an earlier stopped server leaves it set
    monkeypatch.setenv(TOOL_CALL_TIMEOUT_ENV, "1")
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(_silent_on_tool_calls(_echo_app().streamable_http_app()),
                                           host="127.0.0.1", port=port, log_level="warning"))
    serving = asyncio.create_task(server.serve())
    manager = MCPClientManager()
    try:
        for _ in range(200):
            if server.started:
                break
            await asyncio.sleep(0.05)
        manager.register_server(MCPServerConfig(name="silent", command="", transport=TransportType.STREAMABLE_HTTP,
                                                url=f"http://127.0.0.1:{port}/mcp"))
        assert await manager.connect("silent") is True
        result = await asyncio.wait_for(manager.call_tool("silent", "echo", {"text": "hi"}), 30)
        assert (result["reason"], result["error_category"]) == ("mcp_tool_timeout", "provider_failure")
        assert "within 1 s" in result["error"] and await manager.is_connected("silent")
    finally:
        await manager.disconnect("silent")
        server.should_exit = True
        await serving


def test_the_tool_call_timeout_is_configured_and_a_bad_value_keeps_the_default(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    from app.plugins.mcp.session_runner import (
        DEFAULT_TOOL_CALL_TIMEOUT_SECONDS,
        TOOL_CALL_TIMEOUT_ENV,
        tool_call_timeout,
    )

    assert tool_call_timeout() == DEFAULT_TOOL_CALL_TIMEOUT_SECONDS == 300.0
    for value, expected in (("45", 45.0), ("0", 300.0), ("-3", 300.0), ("soon", 300.0), ("inf", 300.0),
                            ("nan", 300.0)):
        monkeypatch.setenv(TOOL_CALL_TIMEOUT_ENV, value)
        assert tool_call_timeout() == expected, value
    import app.plugins.mcp.session_runner as session_runner

    monkeypatch.setattr(session_runner, "_REJECTED", set())
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="app.plugins.mcp.session_runner"):
        monkeypatch.setenv(TOOL_CALL_TIMEOUT_ENV, "forever")
        tool_call_timeout(), tool_call_timeout()
    assert [record.getMessage().count("'forever'") for record in caplog.records] == [1]  # once, not per call


def _slow_app():
    from mcp.server.fastmcp import FastMCP

    app = FastMCP("slow")

    @app.tool()
    async def slow(text: str) -> str:
        await asyncio.sleep(2.5)
        return f"late {text}"

    @app.tool()
    def echo(text: str) -> str:
        return text

    return app


async def _serving(app):
    import uvicorn

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    serving = asyncio.create_task(server.serve())
    for _ in range(200):
        if server.started:
            break
        await asyncio.sleep(0.05)
    assert server.started
    return server, serving, f"http://127.0.0.1:{port}/mcp"


@pytest.mark.asyncio
async def test_a_late_answer_never_reaches_the_next_call_and_a_cancelled_caller_stays_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sse_starlette.sse import AppStatus

    from app.plugins.mcp.session_runner import TOOL_CALL_TIMEOUT_ENV

    monkeypatch.setattr(AppStatus, "should_exit", False)  # process-wide; an earlier stopped server leaves it set
    monkeypatch.setenv(TOOL_CALL_TIMEOUT_ENV, "1")
    server, serving, url = await _serving(_slow_app().streamable_http_app())
    manager = MCPClientManager()
    try:
        manager.register_server(MCPServerConfig(name="slow", command="", transport=TransportType.STREAMABLE_HTTP,
                                                url=url))
        assert await manager.connect("slow") is True
        assert (await manager.call_tool("slow", "slow", {"text": "first"}))["reason"] == "mcp_tool_timeout"
        assert (await manager.call_tool("slow", "echo", {"text": "next"}))["content"][0]["text"] == "next"
        await asyncio.sleep(2)  # the first call's late answer arrives now
        assert (await manager.call_tool("slow", "echo", {"text": "again"}))["content"][0]["text"] == "again"
        monkeypatch.setenv(TOOL_CALL_TIMEOUT_ENV, "30")
        caller = asyncio.create_task(manager.call_tool("slow", "slow", {"text": "dropped"}))
        await asyncio.sleep(0.3)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert caller.cancelled() and await manager.is_connected("slow")
    finally:
        await manager.disconnect("slow")
        server.should_exit = True
        await serving
