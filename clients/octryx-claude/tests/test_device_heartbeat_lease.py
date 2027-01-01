"""A device turn promises heartbeats and sends them until its session closes, for either engine."""

from __future__ import annotations

import contextlib

import pytest

from octryx_claude import device_session, presence_heartbeat
from octryx_claude.platform import PlatformResult, SessionContext
from tests.test_governed_selection import _device


def test_a_claude_device_turn_sends_heartbeats_until_it_closes(launch_env, monkeypatch):
    events = []

    @contextlib.contextmanager
    def running(_state, context):
        events.append(("start", context.session_key))
        yield
        events.append(("stop", context.session_key))

    monkeypatch.setattr(presence_heartbeat, "running", running)
    monkeypatch.setattr(device_session.claude_lifecycle, "finalize",
                        lambda _state, context, _reason: events.append(("finalize", context.session_key)))
    prepared = _device(launch_env["state"], [], ["only"], "")
    assert events == [("start", prepared.session_key)]
    prepared.close()
    assert [name for name, _ in events] == ["start", "stop", "finalize"]


@pytest.mark.parametrize("engine", ["", "claude_code", "codex"])
def test_every_device_registration_promises_heartbeats(launch_env, monkeypatch, engine):
    from octryx_claude import device_session_steps

    sent = []
    monkeypatch.setattr(device_session_steps, "call_control_plane", lambda *_args, body, **_options: (
        sent.append(body) or PlatformResult("ok", state="registered", status_code=200)))
    state = launch_env["state"]
    device_session_steps.register(state, state, SessionContext("https://octryx.example.test", "key", "ws-1", "", ""),
                                  profile="governed", job_id="", engine=engine, http=None)
    assert sent[0]["heartbeat_lease"] is True
    assert sent[0].get("engine") == ("codex" if engine == "codex" else None)
