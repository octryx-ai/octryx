"""Shared helpers for the Codex driver and ACP Codex tests."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace


def codex_prepared(tmp_path: Path, **env: str) -> SimpleNamespace:
    session = tmp_path / "sessions" / "k1"
    session.mkdir(parents=True)
    return SimpleNamespace(
        session_key="k1", model="team-coder", profile="governed", settings_path=session / "settings.json",
        env={"PATH": "/usr/bin:/bin", "OCTRYX_SESSION_KEY": "k1", "OCTRYX_WORKSPACE_ID": "w1",
             "OCTRYX_CLAUDE_HOME": str(tmp_path),
             "ANTHROPIC_BASE_URL": "https://platform.test/api/v1/model-gateway/anthropic", **env},
        extra={"gateway": {"base_url": "https://platform.test", "session_key": "k1", "workspace_id": "w1",
                           "workflow_run": "run-1"},
               "hook_shim": "/opt/octryx/bin/octryx-claude", "permission_mode": "bypassPermissions"})


def stop_replay(*rounds, then=None):
    from octryx_claude import plain_driver
    from octryx_claude.hooks import STOP_VERDICT_FILE
    from octryx_claude.state import write_private_json

    queue = list(rounds)

    def replay(prepared, cwd, shim="", prefix=()):
        answer, judged, *state = queue.pop(0) if len(queue) > 1 else queue[0]
        blocked = (answer or {}).get("decision") == "block"
        captured = plain_driver.deferred_stop_input(prepared) or {}
        if judged:
            write_private_json(plain_driver.deferred_stop_path(prepared).parent / STOP_VERDICT_FILE, {
                "outcome": "ok", "state": state[0] if state else ("blocked" if blocked else "passed"),
                "blocked": blocked, "session_id": captured.get("session_id"), "turn_id": captured.get("turn_id")})
        if then is not None:
            then()
        return answer, judged

    return replay


def codex_launch(monkeypatch, tmp_path: Path, *, launch_env=None, **scenario) -> Path:
    from octryx_claude import cli_session, codex_cli, engine_choice, platform
    from tests.codex_appserver_fake import fake_appserver

    monkeypatch.setattr(platform, "call_control_plane", lambda *a, **kw: platform.PlatformResult(
        "ok", state="finalized", status_code=200))
    if launch_env is not None:
        from octryx_claude.platform import PlatformResult

        state = launch_env["state"]
        state.write_config({**state.config(), "codex_model": "team-coder"})
        models = {"governed": [{"id": "team-coder", "source": "company"}]}
        launch_env["policy"] = PlatformResult("ok", state="allowed", status_code=200,
                                             body={"state": "allowed", "models": models})
    codex = fake_appserver(tmp_path / "bin", **scenario)
    monkeypatch.setenv("OCTRYX_CODEX_PATH", str(codex))
    monkeypatch.setattr(codex_cli, "call_control_plane", cli_session.call_control_plane)  # launch_env's fake
    monkeypatch.setattr(engine_choice, "fetch", lambda *_a, **_k: engine_choice.EngineSetting(
        engine=engine_choice.CODEX, source="workspace", allowed=(engine_choice.CLAUDE_CODE, engine_choice.CODEX),
        known=True))
    return codex
