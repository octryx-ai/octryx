from __future__ import annotations

import json

import pytest

from octryx_claude import acp_session, cli_parsers, profile_choice, seat_status, signer
from octryx_claude.launch_settings import MCP_SERVER_NAME
from octryx_claude.platform import PlatformResult


def _args(*extra: str):
    return cli_parsers.subcommand_parser().parse_args(["acp", *extra])


def test_an_editor_session_opens_like_a_terminal_session_with_hooks_signer_and_platform_mcp(
        launch_env, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = launch_env["state"]

    session = acp_session.open_session(_args(), state, str(tmp_path))

    try:
        assert launch_env["steps"][:1] == ["/client-policy"]
        assert "/sessions/register" in launch_env["steps"] and "/sessions/hook-key" in launch_env["steps"]
        prepared = session.prepared
        assert session.session_id == prepared.session_key and prepared.profile == "governed"
        settings = json.loads(prepared.settings_path.read_text())
        pre_tool = json.dumps(settings["hooks"]["PreToolUse"])
        assert "hook pre-tool-use" in pre_tool
        assert MCP_SERVER_NAME in json.loads(prepared.mcp_path.read_text())["mcpServers"]
        assert prepared.env["OCTRYX_SESSION_KEY"] == prepared.session_key
        assert signer.socket_path(state, prepared.session_key).exists()
    finally:
        session.close()
    assert not signer.socket_path(state, prepared.session_key).exists()


def test_a_refused_registration_is_the_editors_error_and_starts_nothing(launch_env, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    launch_env["register"] = PlatformResult("refused", body={}, status_code=403, state="denied",
                                            reason="workspace_inactive")

    with pytest.raises(acp_session.SessionRefusedError) as refused:
        acp_session.open_session(_args(), launch_env["state"], str(tmp_path))

    assert str(refused.value) == "session not started: registration denied/workspace_inactive"
    assert "/sessions/hook-key" not in launch_env["steps"]


def test_a_refused_hook_key_is_the_editors_error(launch_env, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    launch_env["hook_key"] = PlatformResult("refused", body={}, status_code=409, state="denied",
                                            reason="already_registered")

    with pytest.raises(acp_session.SessionRefusedError) as refused:
        acp_session.open_session(_args(), launch_env["state"], str(tmp_path))

    assert str(refused.value) == "session not started: hook key denied/already_registered"


def test_a_seat_limit_is_said_once_and_a_working_seat_is_remembered(state):
    key = "00000000-0000-4000-8000-0000000000b1"
    marker = state.root / profile_choice.SEAT_SESSION_MARKER

    said = acp_session.seat_turn_notice(state, key, {"status": "error", "error": "rate_limit"})
    again = acp_session.seat_turn_notice(state, key, {"status": "error", "error": "rate_limit"})

    assert "limit is reached (rate_limit" in said and again == ""
    assert seat_status.session_failure(state, key).kind == seat_status.KIND_LIMIT_REACHED
    assert not marker.exists()
    assert acp_session.seat_turn_notice(state, "00000000-0000-4000-8000-0000000000b2", {"status": "success"}) == ""
    assert marker.exists()


def test_a_refused_claude_flag_stops_the_launch_before_the_folder_is_prepared(launch_env, monkeypatch, capsys):
    from octryx_claude import cli, workspace_prep

    prepared = []
    monkeypatch.setattr(workspace_prep, "prepare_terminal", lambda *args: prepared.append(args) or "")

    assert cli.main(["--no-code-intelligence", "--", "--settings=/tmp/other.json"]) != 0

    assert prepared == [] and not launch_env["record"].exists()
    assert "denied: flag_not_allowed (--settings)" in capsys.readouterr().err
