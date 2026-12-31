from __future__ import annotations

import contextlib

from octryx_claude import codex_cli, presence_heartbeat, signer, supervisor
from octryx_claude.platform import PlatformResult
from tests.codex_driver_support import codex_launch


def test_a_refused_hook_key_starts_no_codex(launch_env, tmp_path, monkeypatch, capsys):
    codex_launch(monkeypatch, tmp_path, launch_env=launch_env)
    monkeypatch.chdir(tmp_path)
    launch_env["hook_key"] = PlatformResult("refused", body={}, status_code=409, state="denied",
                                            reason="already_registered")
    started = []
    monkeypatch.setattr(supervisor, "supervise", lambda argv, env: started.append(argv) or 0)

    assert codex_cli.run([], launch_env["state"]) == 2

    assert started == []
    assert "session not started: hook key denied/already_registered" in capsys.readouterr().err


def test_an_unavailable_signer_starts_no_codex(launch_env, tmp_path, monkeypatch, capsys):
    codex_launch(monkeypatch, tmp_path, launch_env=launch_env)
    monkeypatch.chdir(tmp_path)

    def unavailable(*_args):
        raise signer.SignerUnavailableError("socket_path_too_long")

    monkeypatch.setattr(signer, "start_signer", unavailable)
    started = []
    monkeypatch.setattr(supervisor, "supervise", lambda argv, env: started.append(argv) or 0)

    assert codex_cli.run([], launch_env["state"]) == 2

    assert started == []
    assert "session not started: hook signer socket_path_too_long" in capsys.readouterr().err


def test_the_signer_and_heartbeat_run_while_codex_runs_and_close_after(launch_env, tmp_path, monkeypatch):
    codex_launch(monkeypatch, tmp_path, launch_env=launch_env)
    monkeypatch.chdir(tmp_path)
    state = launch_env["state"]
    beats = []

    @contextlib.contextmanager
    def heartbeat(_state, context):
        beats.append(("start", context.session_key))
        yield
        beats.append(("stop", context.session_key))

    monkeypatch.setattr(presence_heartbeat, "running", heartbeat)
    seen = {}

    def supervise(argv, env):
        key = env["OCTRYX_SESSION_KEY"]
        seen.update(key=key, socket=signer.socket_path(state, key).exists(), beats=list(beats))
        return 0

    monkeypatch.setattr(supervisor, "supervise", supervise)

    assert codex_cli.run([], state) == 0

    key = seen["key"]
    assert seen["socket"] is True and seen["beats"] == [("start", key)]
    assert beats == [("start", key), ("stop", key)]
    assert not signer.socket_path(state, key).exists()
