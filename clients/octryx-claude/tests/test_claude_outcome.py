"""The launcher promises heartbeats for a Claude Code session and reports how its process really ended."""

import pytest

from octryx_claude import acp_session, claude_lifecycle, cli, cli_parsers, supervisor
from octryx_claude.platform import PlatformResult

GOVERNED = ["--profile", "governed", "--", "-p", "hi"]


@pytest.fixture
def reasons(launch_env, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    sent = []

    def record(*_args, body, **_options):
        sent.append(body["end_reason"])
        return PlatformResult("ok", state="finalized", status_code=200)

    monkeypatch.setattr(claude_lifecycle, "call_control_plane", record)
    return sent


@pytest.mark.parametrize(("code", "reason"), [
    (0, "process_exit"), (1, "process_error"), (137, "process_error"), (130, "cancelled"), (143, "cancelled")])
def test_the_exit_decides_the_outcome(launch_env, monkeypatch, reasons, code, reason):
    monkeypatch.setattr(supervisor, "supervise", lambda *_: code)
    assert cli.main(GOVERNED) == code
    assert reasons == [reason]
    assert launch_env["bodies"]["/sessions/register"]["heartbeat_lease"] is True


@pytest.mark.parametrize("stage", ["hook_key", "process"])
def test_a_failed_start_is_an_error(launch_env, monkeypatch, reasons, stage):
    def broken(*_args):
        raise OSError

    monkeypatch.setattr(supervisor, "supervise", broken)
    if stage == "hook_key":
        launch_env["hook_key"] = PlatformResult("refused", state="denied", status_code=403)
    assert cli.main(GOVERNED) == 2
    assert reasons == ["process_error"]


def test_a_closed_editor_session_is_a_normal_exit(launch_env, reasons, tmp_path):
    args = cli_parsers.subcommand_parser().parse_args(["acp", "--profile", "governed"])
    session = acp_session.open_session(args, launch_env["state"], str(tmp_path))
    session.close()
    assert reasons == ["process_exit"]
