"""The Teams channel and the calling service meet only in the lower Teams call state package."""

from __future__ import annotations

import ast
import asyncio
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import Message, Session
from app.plugins.channels.teams_plugin import TeamsPlugin
from app.services.speaker import voice_enrollment
from app.services.teams_call_state import audio_ws_token, call_audio, call_events, call_transcript
from app.services.teams_calling import agent_orchestration, call_session_state, live_calls, recording_processor

APP = Path(__file__).resolve().parents[3] / "app"
LOWER = "app.services.teams_call_state"
UPPER = "app.services.teams_calling"


@pytest.fixture
def call_id():
    value = f"call-{uuid.uuid4().hex[:8]}"
    yield value
    call_transcript.cleanup_call_state(value)
    call_audio.end_playback(value)
    voice_enrollment.complete_enrollment(value)


@pytest.fixture
def channel(call_id, monkeypatch):
    plugin = TeamsPlugin("msteams", {"calling_enabled": True, "calling_mode": "graph_recording"})
    plugin._active_calls[call_id] = {"channel_id": "2", "project_id": "ws-1", "https_base": "https://bot.example.com"}
    plugin.started = []

    async def start_record(started_call):
        plugin.started.append(started_call)

    monkeypatch.setattr(plugin, "_start_record", start_record)
    return plugin


def _imports(path: Path) -> set[str]:
    package = ("app", *path.relative_to(APP).parent.parts)
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            anchor = package[: len(package) - node.level + 1] if node.level else ()
            base = ".".join([*anchor, *([node.module] if node.module else [])])
            found.update({base, *(f"{base}.{alias.name}" for alias in node.names)})
    return found


def _notification(call_id: str, operation: str, **data) -> dict:
    return {"@odata.type": "#microsoft.graph.commsNotifications", "value": [{
        "changeType": "updated", "resource": f"/communications/calls/{call_id}",
        "resourceData": {"@odata.type": f"#microsoft.graph.{operation}", **data}}]}


def test_no_plugin_module_imports_the_calling_service_even_inside_a_function():
    offenders = {f"{path.relative_to(APP)}: {name}" for path in (APP / "plugins").rglob("*.py")
                 for name in _imports(path) if name == UPPER or name.startswith(f"{UPPER}.")}
    assert offenders == set()


def test_the_lower_package_depends_only_on_the_clock_and_itself():
    imported = {name for path in (APP / "services/teams_call_state").glob("*.py") for name in _imports(path)
                if name.startswith("app.")}
    assert {name for name in imported if not name.startswith((f"{LOWER}.", "app.time_utils"))} == set()


@pytest.mark.parametrize(("first", "absent"), [
    (f"{LOWER}.call_events, {LOWER}.call_audio, {LOWER}.call_transcript, {LOWER}.audio_ws_token",
     ("app.plugins", UPPER, "app.db", "app.models")),
    ("app.plugins.channels.teams_plugin", (UPPER,)),
    (UPPER, ("app.plugins",)),
])
def test_each_side_loads_first_without_pulling_in_the_other(first, absent):
    code = f"import sys, {first}\nprint([name for name in {absent!r} if name in sys.modules])"
    probe = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=APP.parent, check=False)
    assert (probe.returncode, probe.stdout.strip()) == (0, "[]"), probe.stderr[-600:]


def test_the_calling_service_and_the_lower_package_share_the_state_of_a_call(call_id):
    state = call_session_state.get_call_state(call_id)
    assert call_transcript.find_call_state(call_id) is state
    assert live_calls.live_call(call_id).call_id == call_id
    call_audio.begin_playback(call_id)
    assert call_session_state.is_bot_speaking(call_id) and live_calls.live_call(call_id).is_bot_speaking


def test_an_audio_token_is_bound_to_its_call_single_use_and_expires(call_id, monkeypatch):
    binding = {"channel_id": "2", "project_id": "ws-1"}
    token = audio_ws_token.issue_call_audio_token(call_id, **binding)
    wrong_channel = {**binding, "channel_id": "3"}
    assert audio_ws_token.verify_call_audio_token(call_id, **wrong_channel, token=token) == "call_audio_token_invalid"
    assert audio_ws_token.consume_call_audio_token(call_id, **binding, token=token) is None
    assert audio_ws_token.consume_call_audio_token(call_id, **binding, token=token) == "call_audio_token_invalid"
    revoked = audio_ws_token.issue_call_audio_token(call_id, **binding)
    audio_ws_token.revoke_call_audio_token(call_id)
    assert audio_ws_token.verify_call_audio_token(call_id, **binding, token=revoked) == "call_audio_token_invalid"
    assert audio_ws_token.verify_call_audio_token(call_id, **binding, token=None) == "call_audio_token_missing"
    monkeypatch.setattr(audio_ws_token, "TOKEN_TTL_SECONDS", -1.0)
    expired = audio_ws_token.issue_call_audio_token(call_id, **binding)
    assert audio_ws_token.consume_call_audio_token(call_id, **binding, token=expired) == "call_audio_token_invalid"


async def test_playback_starts_with_a_fresh_event_and_ends_without_one(call_id):
    call_audio.signal_playback_done(call_id)
    assert call_audio.playback_event(call_id) is None and not call_audio.is_bot_speaking(call_id)
    call_audio.begin_playback(call_id)
    first = call_audio.playback_event(call_id)
    call_audio.signal_playback_done(call_id)
    assert first.is_set() and call_audio.is_bot_speaking(call_id)
    call_audio.begin_playback(call_id)
    assert not call_audio.playback_event(call_id).is_set()
    call_audio.end_playback(call_id)
    assert not call_audio.is_bot_speaking(call_id)


async def test_a_played_prompt_signals_the_worker_or_records_but_never_during_enrollment(channel, call_id):
    played = _notification(call_id, "playPromptOperation", status="completed")
    voice_enrollment.start_enrollment(call_id, "Ada", "ws-1")
    call_audio.begin_playback(call_id)
    await channel.receive_webhook(played)
    assert not call_audio.playback_event(call_id).is_set()

    voice_enrollment.complete_enrollment(call_id)
    await channel.receive_webhook(played)
    assert call_audio.playback_event(call_id).is_set()
    await asyncio.sleep(0)
    assert channel.started == []

    call_audio.end_playback(call_id)
    await channel.receive_webhook(played)
    await asyncio.sleep(0)
    assert channel.started == [call_id]


async def test_a_completed_recording_reaches_the_workers_queue(channel, call_id, monkeypatch):
    queue: asyncio.Queue = asyncio.Queue()
    monkeypatch.setattr(recording_processor, "_recording_queue", queue)
    monkeypatch.setattr(recording_processor, "_ensure_worker", lambda: None)
    completed = _notification(call_id, "recordOperation", status="completed",
                              recordingLocation="https://media.example.com/1", recordingAccessToken="t")
    await channel.receive_webhook(completed)
    assert live_calls.recording_queue_size() == 1
    item = queue.get_nowait()
    assert set(item) == set(call_events.CompletedRecording.__annotations__)
    assert (item["call_id"], item["project_id"]) == (call_id, "ws-1")

    call_audio.begin_playback(call_id)
    await channel.receive_webhook(completed)
    assert queue.empty()


async def test_unbound_handlers_are_an_explicit_error_and_the_call_records_again(channel, call_id, monkeypatch, caplog):
    monkeypatch.setattr(call_events, "_handlers", None)
    with pytest.raises(RuntimeError, match="have not been bound"):
        call_events.call_event_handlers()
    await channel.receive_webhook(_notification(call_id, "recordOperation", status="completed",
                                                recordingLocation="https://media.example.com/1"))
    await asyncio.sleep(0)
    assert channel.started == [call_id]
    assert f"Failed to enqueue recording for call {call_id}" in caplog.text


def test_the_handlers_are_bound_once():
    bound = call_events.call_event_handlers()
    call_events.bind_call_event_handlers(bound)

    async def other(_call_id):
        return None

    with pytest.raises(RuntimeError, match="already bound"):
        call_events.bind_call_event_handlers(call_events.CallEventHandlers(bound.recording_completed, other))
    assert call_events.call_event_handlers() is bound


async def test_a_terminated_call_stores_its_transcript_and_summary(channel, call_id, db, auth_user, monkeypatch):
    session = Session(id=str(uuid.uuid4()), user_id=auth_user.id, agent_type="teams_call", status="active",
                      metadata_={"call_id": call_id})
    db.add(session)
    await db.flush()
    state = call_transcript.get_call_state(call_id)
    state.db_session_id = session.id
    state.add_user_segment("status please", 1500, speaker_name="Ada", speaker_source="teams_api")
    state.add_bot_segment("it ships today")

    class Factory:
        async def __aenter__(self):
            return db

        async def __aexit__(self, *_exc):
            return False

    async def summary(transcript, _channel_id, _project_id, _db):
        assert transcript == state.transcript_text
        return "Order status discussed."

    monkeypatch.setattr(call_session_state, "async_session_factory", Factory)
    monkeypatch.setattr(agent_orchestration, "generate_meeting_summary", summary)
    before = asyncio.all_tasks()
    await channel.receive_webhook(_notification(call_id, "call", state="terminated"))
    await asyncio.gather(*(asyncio.all_tasks() - before))

    assert call_transcript.find_call_state(call_id) is None and call_id not in channel.active_calls()
    stored = (await db.execute(select(Session).where(Session.id == session.id))).scalar_one()
    assert (stored.status, stored.metadata_["transcript_segments"]) == ("completed", 2)
    assert [row["speaker"] for row in stored.metadata_["segments_data"]] == ["Ada", "BOT"]
    messages = (await db.execute(select(Message.content).where(Message.session_id == session.id))).scalars().all()
    assert messages == ["Order status discussed."]
