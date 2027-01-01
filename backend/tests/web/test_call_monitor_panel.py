"""The call monitoring panel reads detached snapshots of the live calls, never the stores of the calling service."""

from __future__ import annotations

import dataclasses
import json
import uuid
from types import SimpleNamespace

import pytest

from app.models import Message, Session
from app.plugins import plugin_manager
from app.plugins.channels.teams_plugin import TeamsPlugin
from app.services.speaker import profile_store, voice_enrollment
from app.services.teams_calling import call_session_state

PANEL = "/admin/chat/api/panel/calls"


@pytest.fixture
def call_id():
    value = f"call-{uuid.uuid4().hex[:8]}"
    yield value
    call_session_state.cleanup_call_state(value)
    voice_enrollment.complete_enrollment(value)


def _live_call(call_id: str) -> call_session_state.CallSessionState:
    state = call_session_state.get_call_state(call_id)
    state.project_id, state.channel_id = "ws-1", "7"
    state.add_user_segment("hello there", 1500, speaker_name="Ada", speaker_source="teams_api")
    state.add_bot_segment("hi")
    return state


def test_a_live_call_snapshot_is_detached_and_read_only(call_id):
    from app.services.teams_calling import live_calls

    state = _live_call(call_id)
    calls = live_calls.live_calls()
    call = calls[call_id]
    assert [segment.text for segment in call.segments] == ["hello there", "hi"]
    assert call.transcript_text == state.transcript_text
    with pytest.raises(dataclasses.FrozenInstanceError):
        call.project_id = "ws-2"
    with pytest.raises(dataclasses.FrozenInstanceError):
        call.segments[0].text = "changed"

    calls.clear()
    state.add_bot_segment("later")
    assert len(call.segments) == 2
    assert len(live_calls.live_call(call_id).segments) == 3


def test_reading_an_unknown_call_does_not_start_one(call_id):
    from app.services.teams_calling import live_calls

    assert live_calls.live_call(call_id) is None
    assert call_id not in live_calls.live_calls()


def test_the_teams_channel_hands_out_copies_of_its_calls(call_id):
    channel = TeamsPlugin("msteams", {})
    channel._active_calls[call_id] = {"caller_id": "caller-1"}
    channel.active_calls()[call_id]["caller_id"] = "changed"
    channel.active_calls().clear()
    assert channel.active_calls() == {call_id: {"caller_id": "caller-1"}}


async def test_the_live_view_joins_tracked_and_graph_only_calls(admin_client, monkeypatch, call_id):
    _live_call(call_id)
    voice_enrollment.start_enrollment(call_id, "Ada", "ws-1")
    channel, graph_only = TeamsPlugin("msteams", {}), f"{call_id}-graph"
    channel._active_calls.update({
        call_id: {"caller_display_name": "Ada", "caller_id": "caller-1", "is_direct_call": True},
        graph_only: {"channel_id": "7", "project_id": "ws-1", "caller_display_name": "Grace"},
    })
    monkeypatch.setattr(plugin_manager, "_plugins", {"7": channel})
    profile = SimpleNamespace(name="Ada", project_id="ws-1", enrolled_at="2026-01-01", embedding=[0.1, 0.2])
    monkeypatch.setattr(profile_store, "_profiles", {"ws-1": [profile]})

    response = await admin_client.get(f"{PANEL}/live")
    assert response.status_code == 200, response.text
    payload = response.json()
    calls = {call["call_id"]: call for call in payload["calls"]}

    tracked = calls[call_id]
    assert (tracked["caller_display_name"], tracked["is_direct_call"], tracked["is_graph_active"]) == ("Ada", True, True)
    assert (tracked["duration_ms"], tracked["segment_count"], tracked["is_bot_speaking"]) == (1500, 2, False)
    assert tracked["segments"][0]["speaker"] == "Ada" and tracked["segments"][1]["speaker"] == "BOT"
    assert tracked["enrollment"] == {"speaker_name": "Ada", "state": "AWAITING_SAMPLE", "project_id": "ws-1"}

    untracked = calls[graph_only]
    assert (untracked["caller_display_name"], untracked["segments"], untracked["started_at"]) == ("Grace", [], None)
    assert untracked["is_graph_active"] is True
    assert set(untracked) == set(tracked)

    assert payload["stats"]["active_calls"] == 2
    assert payload["stats"]["enrolled_speakers"] == 1
    assert set(payload["stats"]) == {"active_calls", "tracked_sessions", "recording_queue_size", "temp_audio_files",
                                     "active_enrollments", "enrolled_speakers"}
    assert payload["enrolled_speakers"] == {
        "ws-1:Ada": {"name": "Ada", "project_id": "ws-1", "enrolled_at": "2026-01-01", "embedding_dim": 2}}


async def _stored_call(db, user, call_id: str) -> Session:
    session = Session(id=str(uuid.uuid4()), user_id=user.id, agent_type="teams_call", status="completed",
                      metadata_={"call_id": call_id, "transcript_text": "stored", "segments_data": [{"text": "old"}],
                                 "transcript_segments": 1, "caller_display_name": "Ada"})
    db.add(session)
    await db.flush()
    db.add(Message(id=str(uuid.uuid4()), session_id=session.id, role="user", content="x" * 600))
    await db.flush()
    return session


async def test_call_events_come_from_the_live_call_and_then_from_its_session(admin_client, db, auth_user, call_id):
    session = await _stored_call(db, auth_user, call_id)
    ended = (await admin_client.get(f"{PANEL}/{call_id}/events")).json()
    assert (ended["transcript"], ended["segments"]) == ("stored", [{"text": "old"}])
    assert [len(message["content"]) for message in ended["messages"]] == [500]

    state = _live_call(call_id)
    assert (await admin_client.get(f"{PANEL}/{call_id}/events")).json()["messages"] == []
    state.db_session_id = session.id
    live = (await admin_client.get(f"{PANEL}/{call_id}/events")).json()
    assert live["transcript"] == state.transcript_text
    assert [segment["speaker"] for segment in live["segments"]] == ["Ada", "BOT"]
    assert len(live["messages"]) == 1


async def test_an_unknown_call_has_empty_events(admin_client, call_id):
    response = await admin_client.get(f"{PANEL}/{call_id}/events")
    assert response.json() == {"messages": [], "transcript": "", "segments": []}


async def test_the_history_marks_a_running_call_active(admin_client, db, auth_user, call_id):
    await _stored_call(db, auth_user, call_id)
    _live_call(call_id)
    unstored = f"{call_id}-live"
    _live_call(unstored)
    try:
        response = await admin_client.get(f"{PANEL}/history", params={"search": call_id})
    finally:
        call_session_state.cleanup_call_state(unstored)
    calls = {call["call_id"]: call for call in response.json()["calls"]}
    assert (calls[call_id]["is_active"], calls[call_id]["segments"], calls[call_id]["caller_name"]) == (True, 2, "Ada")
    assert (calls[unstored]["status"], calls[unstored]["db_session_id"]) == ("active", None)


@pytest.mark.parametrize("path", ["live", "history", "log", "call-1/events"])
async def test_the_call_views_stay_admin_only(client, path, call_id):
    _live_call(call_id)
    response = await client.get(f"{PANEL}/{path}")
    assert response.status_code == 401
    assert call_id not in json.dumps(response.json())
