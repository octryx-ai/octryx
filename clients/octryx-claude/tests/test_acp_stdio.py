from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from octryx_claude.acp_load import RESOURCE_NOT_FOUND
from octryx_claude.acp_wire import METHOD_NOT_FOUND, PARSE_ERROR
from octryx_claude.self_update import AUTO_UPDATE_ENV

CLIENT_ROOT = Path(__file__).resolve().parents[1]


def test_octryx_acp_speaks_only_protocol_lines_on_stdout(state):
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
        {"jsonrpc": "2.0", "id": 2, "method": "session/set_mode", "params": {"sessionId": "s-1"}},
        {"jsonrpc": "2.0", "id": 3, "method": "session/load", "params": {"sessionId": "s-1", "cwd": "/"}},
    ]
    stdin = "".join(json.dumps(request) + "\n" for request in requests) + "not json\n"
    env = {**os.environ, "OCTRYX_CLAUDE_HOME": str(state.root), AUTO_UPDATE_ENV: "off"}

    done = subprocess.run([sys.executable, "-m", "octryx_claude", "acp"], input=stdin, capture_output=True,
                          text=True, cwd=CLIENT_ROOT, env=env, timeout=60)

    assert done.returncode == 0, done.stderr
    lines = [json.loads(line) for line in done.stdout.splitlines()]
    by_id = {line.get("id"): line for line in lines}
    assert by_id[1]["result"]["protocolVersion"] == 1
    assert by_id[2]["error"]["code"] == METHOD_NOT_FOUND
    assert by_id[3]["error"]["code"] == RESOURCE_NOT_FOUND  # nothing was ever made in this state folder
    assert by_id[None]["error"]["code"] == PARSE_ERROR
    assert len(lines) == 4


def test_sigterm_closes_the_sessions_runtimes(tmp_path):
    process = subprocess.Popen([sys.executable, "-m", "tests.acp_fake_agent"], cwd=CLIENT_ROOT,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for request in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
            {"jsonrpc": "2.0", "id": 2, "method": "session/new", "params": {"cwd": str(tmp_path), "mcpServers": []}},
        ):
            process.stdin.write(json.dumps(request).encode() + b"\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline())["id"] == request["id"]

        process.send_signal(signal.SIGTERM)

        _out, err = process.communicate(timeout=30)
    finally:
        process.kill()
    assert process.returncode == 0
    assert b"runtime closed" in err
