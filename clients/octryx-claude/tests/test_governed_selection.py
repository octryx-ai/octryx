"""The CLI and device must agree on the effective company model before registration."""

import json
import time
from pathlib import Path

import pytest

from octryx_claude import cli, launch
from octryx_claude.device_session import SessionRefusedError, prepare_session
from octryx_claude.platform import PlatformResult
from octryx_claude.tokens import GATEWAY_AUDIENCE
from tests.test_device_jobs_session import _control_plane


def _models(ids):
    return {"governed": [{"id": item, "source": "company"} for item in ids]}


def _device(state, record, ids, requested, engine=""):
    state.with_credential_set("device").write_credentials({
        "base_url": "https://octryx.example.test", "client_id": "test", "refresh_token": "device-refresh",
        "tokens": {GATEWAY_AUDIENCE: {"access_token": "device-gateway", "expires_at": time.time() + 3600}}})
    with _control_plane(record, models=_models(ids)) as http:
        return prepare_session(state, base_url="https://octryx.example.test", workspace_id="ws-1",
                               profile="governed", folder=str(state.root), model=requested, http=http,
                               shim=Path("/bin/octryx-claude"), engine=engine)


@pytest.mark.parametrize(("ids", "requested", "expected"), [
    (["only"], "", "only"),
    (["other", "chosen"], "chosen", "chosen"),
    (["other", launch.DEFAULT_ALIASES["main"]], "", launch.DEFAULT_ALIASES["main"]),
])
def test_governed_routes_match_in_both_launchers(launch_env, ids, requested, expected):
    state = launch_env["state"]
    launch_env["policy"] = PlatformResult("ok", state="allowed", status_code=200,
                                         body={"state": "allowed", "models": _models(ids)})
    flags = ["--model", requested] if requested else []
    assert cli.main(["--profile", "governed", "--", *flags, "-p", "hi"]) == 0
    child = json.loads(launch_env["record"].read_text())["env"]
    prepared = _device(state, [], ids, requested)
    try:
        assert prepared.model == expected
        settings = json.loads(prepared.settings_path.read_text())
        for env in (child, prepared.env, settings["env"]):
            assert env["ANTHROPIC_MODEL"] == env["CLAUDE_CODE_SUBAGENT_MODEL"] == expected
            assert env["ANTHROPIC_SMALL_FAST_MODEL"] in ids
            assert env["ANTHROPIC_DEFAULT_OPUS_MODEL"] in ids
    finally:
        prepared.close()


@pytest.mark.parametrize(("ids", "requested"), [
    ([], ""), (["one", "two"], ""), (["one"], "unlisted"), (["malformed id"], ""),
])
def test_no_unapproved_or_ambiguous_model_starts_a_session(launch_env, ids, requested):
    launch_env["policy"] = PlatformResult("ok", state="allowed", status_code=200,
                                         body={"state": "allowed", "models": _models(ids)})
    flags = [f"--model={requested}"] if requested else []
    assert cli.main(["--profile", "governed", "--", *flags, "-p", "hi"]) != 0
    assert "/sessions/register" not in launch_env["steps"]
    record = []
    with pytest.raises(SessionRefusedError, match="model_not_offered"):
        _device(launch_env["state"], record, ids, requested)
    assert not any(r.url.path.endswith("/sessions/register") for r in record)


@pytest.mark.parametrize(("name", "key"), [("opus", "opus"), ("haiku", "small_fast"), ("sonnet", "main")])
def test_cli_checks_the_configured_target_of_claude_short_names(launch_env, name, key, capsys):
    state = launch_env["state"]
    state.write_config({**state.config(), "aliases": {key: "approved"}})
    launch_env["policy"] = PlatformResult("ok", state="allowed", status_code=200,
                                         body={"state": "allowed", "models": _models(["approved", "other"])})
    assert cli.main(["--profile", "governed", "--", "--model", name, "-p", "hi"]) == 0
    assert "model approved (from --model)" in capsys.readouterr().err
    child = json.loads(launch_env["record"].read_text())["env"]
    assert child[f"ANTHROPIC_DEFAULT_{name.upper()}_MODEL"] == child["ANTHROPIC_MODEL"] == "approved"


def test_a_short_name_never_replaces_an_unapproved_target_with_another_model(launch_env):
    launch_env["policy"] = PlatformResult("ok", state="allowed", status_code=200,
                                         body={"state": "allowed", "models": _models(["other"])})
    assert cli.main(["--profile", "governed", "--", "--model=opus", "-p", "hi"]) != 0
    assert "/sessions/register" not in launch_env["steps"]


@pytest.mark.parametrize("flags", [["--model="], ["--model", "one", "--model=one"], ["--model"]])
def test_ambiguous_or_empty_flag_is_not_a_default(launch_env, flags):
    launch_env["policy"] = PlatformResult("ok", state="allowed", status_code=200,
                                         body={"state": "allowed", "models": _models(["one"])})
    assert cli.main(["--profile", "governed", "--", *flags]) != 0
    assert "/sessions/register" not in launch_env["steps"]


@pytest.mark.parametrize(("ids", "label"), [
    ([], "unavailable"), (["only"], "only"), (["one", "two"], "selection required (use --model)"),
])
def test_status_predicts_the_same_governed_choice(launch_env, ids, label):
    from octryx_claude import status_block

    policy = PlatformResult("ok", state="allowed", status_code=200,
                            body={"state": "allowed", "models": _models(ids)})
    lines = status_block.lines_for(launch_env["state"], policy, "ok", workspace="Workspace", requested="governed",
                                   model="unavailable-main", upcoming=True)
    assert any(f"next session: governed, model {label} (" in line for line in lines)
