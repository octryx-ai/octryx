import pytest

from octryx_claude import acp_session, cli_parsers, codex_cli, platform, supervisor, workspace_prep
from tests.codex_driver_support import codex_launch
from tests.test_governed_selection import _device


@pytest.fixture
def endings(launch_env, monkeypatch, tmp_path):
    codex_launch(monkeypatch, tmp_path, launch_env=launch_env)
    monkeypatch.chdir(tmp_path)
    records = []

    def record(state, context, method, path, **options):
        assert path == "/sessions/finalize"
        records.append((context.session_key, options))
        return platform.PlatformResult("ok", state="finalized", status_code=200)

    monkeypatch.setattr(platform, "call_control_plane", record)
    return records


@pytest.mark.parametrize("code", [0, 1, 130, 143])
def test_terminal_closes_once_and_preserves_exit_code(launch_env, monkeypatch, endings, code):
    keys = []
    monkeypatch.setattr(supervisor, "supervise", lambda argv, env: keys.append(env["OCTRYX_SESSION_KEY"]) or code)
    assert codex_cli.run([], launch_env["state"]) == code
    assert [key for key, _ in endings] == keys
    expected = "process_exit" if code == 0 else "cancelled" if code in (130, 143) else "process_error"
    assert endings[0][1]["body"] == {"end_reason": expected}
    assert endings[0][1]["retry"] is True
    assert launch_env["bodies"]["/sessions/register"]["heartbeat_lease"] is True


@pytest.mark.parametrize("stage", ["workspace", "signer", "process"])
def test_registered_startup_errors_close(launch_env, monkeypatch, endings, stage):
    if stage == "workspace":
        monkeypatch.setattr(workspace_prep, "prepare_terminal", lambda *_: "not_allowed")
    elif stage == "signer":
        launch_env["hook_key"] = platform.PlatformResult("refused", state="denied", status_code=403)
    else:
        def failed(*args):
            raise OSError

        monkeypatch.setattr(supervisor, "supervise", failed)
    assert codex_cli.run([], launch_env["state"]) == 2
    assert len(endings) == 1


def test_editor_closes_only_once_at_editor_close(launch_env, tmp_path, endings):
    args = cli_parsers.subcommand_parser().parse_args(["acp", "--engine", "codex"])
    session = acp_session.open_codex_session(args, launch_env["state"], str(tmp_path))
    assert not endings
    session.close()
    session.close()
    assert [key for key, _ in endings] == [session.session_id]


def test_device_closes_once_at_end_of_job(launch_env, endings):
    prepared = _device(launch_env["state"], [], ["team-coder"], "", engine="codex")
    assert not endings
    prepared.close()
    prepared.close()
    assert [key for key, _ in endings] == [prepared.session_key]
    assert endings[0][1]["body"]["end_reason"] == "process_error"  # no turn result was produced


def test_finalize_failure_cannot_change_exit_or_print_exception(launch_env, endings, monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise RuntimeError("sensitive-detail")

    monkeypatch.setattr(platform, "call_control_plane", fail)
    monkeypatch.setattr(supervisor, "supervise", lambda *args: 130)
    assert codex_cli.run([], launch_env["state"]) == 130
    err = capsys.readouterr().err
    assert "finalization failed" in err and "sensitive-detail" not in err


def test_invalid_seat_registration_is_also_closed(launch_env, endings, monkeypatch):
    from octryx_claude import codex_seat

    monkeypatch.setattr(codex_seat, "logged_in", lambda *_: True)
    assert codex_cli.run(["--profile", "seat"], launch_env["state"]) == 2
    assert len(endings) == 1


def test_cancel_during_device_preparation_closes_the_late_session():
    import asyncio
    import threading
    from types import SimpleNamespace

    from octryx_claude.device_job_run import TurnRunner

    started, finish, closed = threading.Event(), threading.Event(), threading.Event()

    def prepare(_offer):
        started.set()
        finish.wait(2)
        return SimpleNamespace(close=closed.set)

    async def cancel():
        runner = SimpleNamespace(_prepare=prepare)
        task = asyncio.create_task(TurnRunner._prepare_async(runner, {}))
        assert await asyncio.to_thread(started.wait, 2)
        task.cancel()
        finish.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert await asyncio.to_thread(closed.wait, 2)

    asyncio.run(cancel())


def test_failed_upload_still_releases_device_session():
    import asyncio
    from types import SimpleNamespace

    from octryx_claude.device_job_run import TurnRunner

    closed = []

    def fail():
        raise OSError

    runner = SimpleNamespace(turns={"job": True}, _save_running=lambda: None, _status=lambda: None)
    prepared = SimpleNamespace(close=lambda: closed.append(True), env={})
    with pytest.raises(OSError):
        asyncio.run(TurnRunner._end_turn(runner, SimpleNamespace(job_id="job"), prepared,
                                         SimpleNamespace(stop=fail), None))
    assert closed == [True] and not runner.turns


@pytest.mark.parametrize(("status", "cancelled", "reason"), [
    ("success", False, "process_exit"), ("error", False, "process_error"), ("success", True, "cancelled"),
])
def test_device_only_reports_success_after_a_successful_turn(status, cancelled, reason):
    from octryx_claude.codex_lifecycle import Outcome

    outcome = Outcome("process_error")
    outcome.turn_finished(status, cancelled=cancelled)
    assert outcome.reason == reason
