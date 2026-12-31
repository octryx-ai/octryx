import os

import pytest

from octryx_claude import codex_cli, codex_config
from octryx_claude.device_session import SessionRefusedError
from octryx_claude.platform import PlatformResult
from tests.codex_driver_support import codex_launch, codex_prepared
from tests.test_governed_selection import _device, _models


@pytest.fixture
def selection(launch_env, monkeypatch, tmp_path):
    codex_launch(monkeypatch, tmp_path)
    monkeypatch.chdir(tmp_path)
    state = launch_env["state"]
    state.write_config({**state.config(), "aliases": {"main": "chat"}, "codex_model": "coder"})
    ids = ["chat", "coder", "other"]
    launch_env["policy"] = PlatformResult("ok", state="allowed", status_code=200,
                                         body={"state": "allowed", "models": _models(ids)})
    seen = []
    monkeypatch.setattr(codex_cli, "_run_session", lambda *args: seen.append(args[3].model) or 0)
    return state, ids, seen


@pytest.mark.parametrize("flags", [[], ["--model", "other"], ["--", "exec", "-mother"],
                                   ["--", "exec", "--model=other"], ["--", "-m", "other"]])
def test_codex_selection(selection, flags):
    state, ids, seen = selection
    assert codex_cli.run(flags, state) == 0
    prepared = _device(state, [], ids, "other" if flags else "", engine="codex")
    try:
        assert seen == [prepared.model] == ["other" if flags else "coder"]
    finally:
        prepared.close()


@pytest.mark.parametrize("configured", ["", "unknown", "coder\n"])
def test_no_implicit_chat_fallback(selection, launch_env, configured):
    state, ids, seen = selection
    state.write_config({**state.config(), "codex_model": configured})
    assert codex_cli.run([], state) == 2
    assert not seen and "/sessions/register" not in launch_env["steps"]
    record = []
    with pytest.raises(SessionRefusedError, match="codex_model_not_configured|model_not_offered"):
        _device(state, record, ids, "", engine="codex")
    assert not any(r.url.path.endswith("/sessions/register") for r in record)


@pytest.mark.parametrize("flags", [["--model", "unknown"], ["--", "exec", "-mwrong"], ["--model="],
                                   ["--", "--model"], ["--model", "coder", "--", "-m", "other"],
                                   ["--model=coder", "--model=other"]])
def test_no_invalid_override(selection, launch_env, flags):
    state, _, seen = selection
    assert codex_cli.run(flags, state) == 2
    assert not seen and "/sessions/register" not in launch_env["steps"]


def test_git_credentials_never_reach_codex_or_its_wrapper(tmp_path):
    prepared = codex_prepared(tmp_path, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.extraHeader",
                              GIT_CONFIG_VALUE_0="private-header")
    for env in (codex_config.environment(prepared, tmp_path), codex_config.hook_env(prepared)):
        assert not any(key.startswith("GIT_CONFIG_") for key in env)


def test_runner_keeps_only_its_safe_directory_in_shell_and_hooks(monkeypatch, tmp_path):
    import tomllib

    monkeypatch.setattr("octryx_claude.runner.agent_uid", lambda: os.getuid())
    prepared = codex_prepared(tmp_path, GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="http.extraHeader",
                              GIT_CONFIG_VALUE_0="private-header", GIT_CONFIG_KEY_1="safe.directory",
                              GIT_CONFIG_VALUE_1=str(tmp_path))
    expected = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": str(tmp_path)}
    for env in (codex_config.environment(prepared, tmp_path), codex_config.hook_env(prepared)):
        assert {k: v for k, v in env.items() if k.startswith("GIT_CONFIG_")} == expected
    assert codex_config.shell_environment(prepared)["set"] == expected
    home = codex_config.prepare_home(prepared, sandboxed=True)
    config = tomllib.loads((home / "config.toml").read_text())
    assert config["shell_environment_policy"]["set"] == expected
