from __future__ import annotations

import asyncio
import json
import os
import stat
import time

import pytest

from octryx_claude import engine_choice
from octryx_claude.acp_load import NOT_KEPT_NOTICE, RESOURCE_NOT_FOUND, SESSION_NOT_LOADED
from octryx_claude.acp_server import AcpAgent
from octryx_claude.acp_store import MAX_ENTRIES, MAX_ENTRY_BYTES, MAX_SESSIONS, STORE_DIR, AcpStore, History
from octryx_claude.state import LocalState

from .acp_support import Client, Opener, ScriptedClaude, sign_in

FIRST, SECOND = "00000000-0000-4000-8000-0000000000b1", "00000000-0000-4000-8000-0000000000b2"
SECRET = "password=hunter2"
PROMPT = [{"type": "text", "text": "Run the tests"},
          {"type": "resource", "resource": {"uri": "file:///repo/.env", "text": SECRET}}]


class KeyedOpener(Opener):
    def __init__(self, key: str, *, workspace_id: str = "w-1", profile: str = "governed") -> None:
        super().__init__()
        self.key, self.workspace_id, self.profile = key, workspace_id, profile

    def __call__(self, cwd: str):
        session = super().__call__(cwd)
        session.session_id, session.workspace_id, session.profile = self.key, self.workspace_id, self.profile
        session.prepared.session_key = self.key
        return session


async def _agent(state, opener: Opener, engine: str = engine_choice.CLAUDE_CODE) -> tuple[Client, dict]:
    client = Client()
    await client.start(AcpAgent(opener, engine=engine, store=AcpStore(state)))
    initialized = await client.request("initialize", {"protocolVersion": 1, "clientCapabilities": {}})
    return client, initialized["result"]


@pytest.fixture(autouse=True)
def _fresh_claude():
    ScriptedClaude.instances.clear()
    ScriptedClaude.hold_next = False


@pytest.fixture
def state(tmp_path):
    state = LocalState(tmp_path / "state").ensure()
    sign_in(state, "user-1")
    return state


@pytest.mark.asyncio
async def test_a_session_is_loaded_after_its_process_ended_and_resumes_the_engines_conversation(state, tmp_path):
    work = str(tmp_path)
    client, capabilities = await _agent(state, KeyedOpener(FIRST))
    assert capabilities["agentCapabilities"]["loadSession"] is True
    assert (await client.request("session/new", {"cwd": work, "mcpServers": []}))["result"] == {"sessionId": FIRST}
    await client.request("session/prompt", {"sessionId": FIRST, "prompt": PROMPT})
    await client.stop()

    folder, kept = state.root / STORE_DIR, state.root / STORE_DIR / f"{FIRST}.json"
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700 and stat.S_IMODE(kept.stat().st_mode) == 0o600
    stored = kept.read_text()
    # A tool call keeps its name and outcome; its input, output and an embedded file's text are never kept.
    assert "Run the tests" in stored and "Running the tests." in stored
    assert SECRET not in stored and "make test" not in stored and "2 passed" not in stored

    client, _ = await _agent(state, KeyedOpener(SECOND))
    loaded = await client.request("session/load", {"sessionId": FIRST, "cwd": work, "mcpServers": []})
    assert loaded["result"] == {}
    replayed = [update["update"] for update in client.updates]
    assert [update["sessionUpdate"] for update in replayed] == ["user_message_chunk", "agent_message_chunk",
                                                                "tool_call"]
    assert replayed[0]["content"]["text"] == "Run the tests\n\n[context: file:///repo/.env]"
    assert (replayed[2]["title"], replayed[2]["kind"], replayed[2]["status"]) == ("Bash", "execute", "completed")
    await client.request("session/prompt", {"sessionId": FIRST, "prompt": PROMPT[:1]})
    resumed = ScriptedClaude.instances[-1].options
    assert resumed.resume == "cs-1" and "session-id" not in resumed.extra_args  # the old conversation, continued
    assert {update["sessionId"] for update in client.updates} == {FIRST}
    await client.stop()


@pytest.mark.asyncio
async def test_a_load_is_refused_typed_when_anything_it_was_made_with_changed(state, tmp_path):
    work = str(tmp_path)
    client, _ = await _agent(state, KeyedOpener(FIRST))
    await client.request("session/new", {"cwd": work, "mcpServers": []})
    await client.stop()
    other_folder = tmp_path / "other"
    other_folder.mkdir()

    async def refused(params: dict, opener: Opener | None = None, engine: str = engine_choice.CLAUDE_CODE):
        client, _ = await _agent(state, opener or KeyedOpener(SECOND), engine)
        answer = await client.request("session/load", {"sessionId": FIRST, "cwd": work, "mcpServers": [], **params})
        await client.stop()
        return answer["error"]

    for engine, params, reason in ((engine_choice.CODEX, {}, "engine_changed"),
                                   (engine_choice.CLAUDE_CODE, {"cwd": str(other_folder)}, "cwd_changed")):
        error = await refused(params, engine=engine)
        assert (error["code"], error["data"]["reason"]) == (SESSION_NOT_LOADED, reason)
    for opener, reason in ((KeyedOpener(SECOND, workspace_id="w-2"), "workspace_changed"),
                           (KeyedOpener(SECOND, profile="seat"), "profile_changed")):
        assert (await refused({}, opener))["data"]["reason"] == reason
        assert opener.closed == 1  # the session it opened to check is closed again
    sign_in(state, "user-2")
    assert (await refused({}))["data"]["reason"] == "user_changed"
    sign_in(state, "user-1")

    client, _ = await _agent(state, KeyedOpener(SECOND))
    await client.request("session/load", {"sessionId": FIRST, "cwd": work, "mcpServers": []})
    again = await client.request("session/load", {"sessionId": FIRST, "cwd": work, "mcpServers": []})
    assert again["error"]["data"]["reason"] == "session_open"
    await client.stop()

    AcpStore(state).forget(FIRST)
    for unknown in (FIRST, "../credentials", "never-made"):
        assert (await refused({"sessionId": unknown}))["code"] == RESOURCE_NOT_FOUND


def test_an_answer_streams_into_one_text_and_a_notice_around_it_stays_its_own():
    history = History()
    for chunk, ends in (("Notice before.", True), ("Wrote ", False), ("the marker.", True), ("Not verified.", True)):
        history.agent(chunk)
        if ends:
            history.end_text()
    assert [entry["text"] for entry in history.entries] == ["Notice before.", "Wrote the marker.", "Not verified."]


def test_the_kept_history_is_bounded_and_old_sessions_are_pruned(state):
    history = History()
    for index in range(MAX_ENTRIES + 5):
        history.user(f"prompt {index}")
    assert len(history.entries) == MAX_ENTRIES and history.trimmed
    replayed = history.replay()
    assert "no longer kept" in replayed[0]["content"]["text"] and replayed[1]["content"]["text"] == "prompt 5"

    store = AcpStore(state)
    for index in range(MAX_SESSIONS + 2):
        store.write({"session_id": f"s-{index}", "history": []})
        os.utime(store.path(f"s-{index}"), (time.time() - 100 + index, time.time() - 100 + index))
    old = store.path("s-60")
    store.write({"session_id": "s-60", "history": []})
    os.utime(old, (time.time() - 31 * 86400, time.time() - 31 * 86400))
    store.prune()
    kept = {found.stem for found in (state.root / STORE_DIR).glob("*.json")}
    assert len(kept) == MAX_SESSIONS - 1 and "s-0" not in kept and "s-60" not in kept


async def _made(state, work: str) -> None:
    client, _ = await _agent(state, KeyedOpener(FIRST))
    await client.request("session/new", {"cwd": work, "mcpServers": []})
    await client.stop()


async def _load(state, work: str, opener: Opener | None = None) -> dict:
    client, _ = await _agent(state, opener or KeyedOpener(SECOND))
    answer = await client.request("session/load", {"sessionId": FIRST, "cwd": work, "mcpServers": []})
    await client.stop()
    return answer


@pytest.mark.asyncio
async def test_a_store_that_cannot_write_never_fails_a_finished_turn(state, tmp_path, monkeypatch):
    def full(_store, _record):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(AcpStore, "write", full)
    client, _ = await _agent(state, KeyedOpener(FIRST))
    assert (await client.request("session/new", {"cwd": str(tmp_path), "mcpServers": []}))["result"]
    for _turn in range(2):
        answer = await client.request("session/prompt", {"sessionId": FIRST, "prompt": PROMPT[:1]})
        assert answer["result"] == {"stopReason": "end_turn"}
    said = [update["update"]["content"]["text"] for update in client.updates
            if update["update"]["sessionUpdate"] == "agent_message_chunk"]
    assert said.count(NOT_KEPT_NOTICE) == 1  # said once, before the next turn
    await client.stop()


@pytest.mark.asyncio
async def test_an_unreadable_record_is_refused_before_any_session_opens(state, tmp_path):
    work = str(tmp_path)
    await _made(state, work)
    kept = AcpStore(state).path(FIRST)
    record = json.loads(kept.read_text())
    for broken in ("{not json", json.dumps({**record, "history": [1, 2]}), json.dumps({**record, "resume_id": 7})):
        kept.write_text(broken)
        opener = KeyedOpener(SECOND)
        assert (await _load(state, work, opener))["error"]["data"]["reason"] == "state_unreadable"
        assert opener.cwds == []
    assert AcpStore(state).path("a" * 10 + "\n") is None


@pytest.mark.asyncio
async def test_a_session_is_held_by_one_load_and_one_process_at_a_time(state, tmp_path):
    work = str(tmp_path)
    await _made(state, work)
    held = AcpStore(state).hold(FIRST)  # another `octryx acp` process that has the session open
    opener = KeyedOpener(SECOND)
    assert (await _load(state, work, opener))["error"]["data"]["reason"] == "session_open"
    assert opener.closed == 1
    held.close()
    client, _ = await _agent(state, KeyedOpener(SECOND))
    load = {"sessionId": FIRST, "cwd": work, "mcpServers": []}
    answers = await asyncio.gather(client.request("session/load", load), client.request("session/load", load))
    assert sorted("result" in answer for answer in answers) == [False, True]
    assert [answer["error"]["data"]["reason"] for answer in answers if "error" in answer] == ["session_open"]
    await client.stop()


@pytest.mark.asyncio
async def test_signed_out_a_session_is_not_kept_and_a_load_says_why(state, tmp_path):
    work = str(tmp_path)
    await _made(state, work)
    state.write_credentials({})
    assert (await _load(state, work))["error"]["data"]["reason"] == "not_signed_in"
    client, _ = await _agent(state, KeyedOpener(SECOND))
    await client.request("session/new", {"cwd": work, "mcpServers": []})
    await client.stop()
    assert AcpStore(state).path(SECOND).exists() is False


def test_one_long_answer_is_cut_at_its_own_bound():
    history = History()
    history.agent("x" * (MAX_ENTRY_BYTES * 2))
    for _chunk in range(3):
        history.agent("y" * MAX_ENTRY_BYTES)
    (entry,) = history.entries
    assert len(entry["text"].encode()) < MAX_ENTRY_BYTES + 16 and entry["text"].endswith("[…]\n")
