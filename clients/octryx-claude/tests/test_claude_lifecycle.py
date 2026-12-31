"""Claude Code sessions: the knowledge check before the start and the outcome the launcher reports at the end."""

import json

import httpx
import pytest

from octryx_claude import (
    acp_session,
    claude_lifecycle,
    claude_readiness,
    cli,
    cli_launch,
    cli_parsers,
    session_hooks,
    skills,
    supervisor,
)
from octryx_claude.platform import PlatformResult
from tests.test_analyze_cli import _seat
from tests.test_governed_selection import _device

GOVERNED = ["--profile", "governed", "--"]


@pytest.fixture
def endings(launch_env, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    records = []

    def record(state, context, method, path, **options):
        assert (method, path) == ("POST", "/sessions/finalize")
        records.append((context.session_key, options))
        return PlatformResult("ok", state="finalized", status_code=200)

    monkeypatch.setattr(claude_lifecycle, "call_control_plane", record)
    return records


def _no_process(monkeypatch):
    monkeypatch.setattr(supervisor, "supervise", lambda *_: pytest.fail("unexpected Claude Code process"))


@pytest.mark.parametrize("code", [0, 1, 137])
def test_a_session_without_its_own_end_is_closed_once_with_the_exit_code_kept(launch_env, monkeypatch, endings, code):
    keys = []
    monkeypatch.setattr(supervisor, "supervise", lambda argv, env: keys.append(env["OCTRYX_SESSION_KEY"]) or code)
    assert cli.main([*GOVERNED, "-p", "hi"]) == code
    assert [key for key, _ in endings] == keys
    assert endings[0][1]["retry"] is True


@pytest.mark.parametrize("answer", [200, 503])
def test_the_launcher_confirms_a_normal_exit_after_the_session_end_hook(launch_env, monkeypatch, endings, answer):
    state = launch_env["state"]

    def child(argv, env):
        for name in ("OCTRYX_SESSION_KEY", "OCTRYX_BASE_URL", "OCTRYX_WORKSPACE_ID"):
            monkeypatch.setenv(name, env[name])
        monkeypatch.setattr(session_hooks, "_read_hook_input", lambda: {"reason": "prompt_input_exit"})
        transport = httpx.MockTransport(lambda _: httpx.Response(answer, json={"state": "finalized"}))
        with httpx.Client(transport=transport) as http:
            return session_hooks.run_session_end(state, http)

    monkeypatch.setattr(supervisor, "supervise", child)
    assert cli.main([*GOVERNED, "-p", "hi"]) == 0
    # Only the reason: the hook's digest and summary stay as they are on the platform.
    assert [options["body"] for _, options in endings] == [{"end_reason": "process_exit"}]


@pytest.mark.parametrize("stage", ["run", "skills", "flag", "workspace", "hook_key", "process"])
def test_every_failed_start_after_registration_is_closed(launch_env, monkeypatch, endings, stage):
    def refuse(error):
        def run(*_args, **_kwargs):
            raise error
        return run

    args, expected = ["-p", "hi"], 2
    if stage == "run":
        monkeypatch.setattr(cli_launch.cli_session, "show_run", refuse(RuntimeError("broken")))
    elif stage == "skills":
        monkeypatch.setattr(skills, "prepare", refuse(skills.SkillDeliveryRefusedError("digest_mismatch")))
    elif stage == "flag":
        args = ["--settings", "x"]
    elif stage == "workspace":
        monkeypatch.setattr(cli_launch.workspace_prep, "prepare_terminal", lambda *_: "not_allowed")
    elif stage == "hook_key":
        launch_env["hook_key"] = PlatformResult("refused", state="denied", status_code=403)
    if stage == "process":
        monkeypatch.setattr(supervisor, "supervise", refuse(OSError()))
    else:
        _no_process(monkeypatch)
    if stage == "run":
        with pytest.raises(RuntimeError):
            cli.main([*GOVERNED, *args])
    else:
        assert cli.main([*GOVERNED, *args]) == expected
    assert len(endings) == 1


def test_an_unregistered_session_is_not_closed(launch_env, endings):
    launch_env["register"] = PlatformResult("refused", state="denied", status_code=403)
    assert cli.main([*GOVERNED, "-p", "hi"]) == 2
    assert endings == []


def test_a_failed_closing_keeps_the_exit_code_and_prints_no_detail(launch_env, monkeypatch, endings, capsys):
    def fail(*_args, **_kwargs):
        raise RuntimeError("sensitive-detail")

    monkeypatch.setattr(claude_lifecycle, "call_control_plane", fail)
    monkeypatch.setattr(supervisor, "supervise", lambda *_: 130)
    assert cli.main([*GOVERNED, "-p", "hi"]) == 130
    err = capsys.readouterr().err
    assert "session finalization failed" in err and "sensitive-detail" not in err


def test_an_editor_session_is_closed_at_its_end_or_failed_start(launch_env, monkeypatch, tmp_path, endings):
    args = cli_parsers.subcommand_parser().parse_args(["acp", "--profile", "governed"])
    session = acp_session.open_session(args, launch_env["state"], str(tmp_path))
    assert endings == []
    session.close()
    session.close()
    assert [key for key, _ in endings] == [session.session_id]
    monkeypatch.setattr(cli_launch.workspace_prep, "prepare_terminal", lambda *_: "not_allowed")
    with pytest.raises(acp_session.SessionRefusedError):
        acp_session.open_session(args, launch_env["state"], str(tmp_path))
    assert len(endings) == 2


def test_a_device_session_whose_turn_never_ran_is_closed_once(launch_env, monkeypatch, endings):
    from octryx_claude import device_session

    prepared = _device(launch_env["state"], [], ["only"], "")
    assert endings == []
    prepared.close()
    prepared.close()
    assert [key for key, _ in endings] == [prepared.session_key]  # no SessionEnd hook ran

    def refuse(*_args, **_kwargs):
        raise device_session.SessionRefusedError("hook_signer_failed")

    monkeypatch.setattr(device_session, "_start_signer", refuse)
    with pytest.raises(device_session.SessionRefusedError):
        _device(launch_env["state"], [], ["only"], "")
    assert len(endings) == 2


def test_an_analysis_never_starts_without_the_knowledge_tools(launch_env, monkeypatch, endings, capsys):
    _seat(launch_env)
    _no_process(monkeypatch)
    monkeypatch.setattr(claude_readiness, "knowledge_refusal", lambda *_: "http_503")
    assert cli.main(["analyze", "INC0000103"]) == 2
    assert "session not started: platform_tools_unavailable: http_503" in capsys.readouterr().err
    assert len(endings) == 1


@pytest.mark.parametrize("reason", ["", "timeout"])
def test_other_sessions_start_and_name_missing_knowledge_tools(launch_env, monkeypatch, endings, capsys, reason):
    monkeypatch.setattr(claude_readiness, "knowledge_refusal", lambda *_: reason)
    assert cli.main([*GOVERNED, "-p", "hi"]) == 0
    assert json.loads(launch_env["record"].read_text())["socket_present"] is True
    assert ("platform_tools_unavailable: timeout" in capsys.readouterr().err) is bool(reason)
