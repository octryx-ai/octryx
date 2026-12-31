"""The voice profile store, the unknown caller of an enrollment and the published prompt audio."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.channels import speakers
from app.api.routes.error_contracts import domain_error_handler
from app.exceptions.base import OctryxError
from app.services.speaker import profile_store, voice_enrollment
from app.services.speaker.profile_store import SpeakerProfile
from app.services.teams_call_state import call_audio


class _Embedding(list):
    def tolist(self) -> list[float]:
        return list(self)


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setattr(profile_store, "_profiles", {})
    monkeypatch.setattr(profile_store, "_PROFILES_FILE", tmp_path / "speakers.json")
    monkeypatch.setattr(profile_store, "_load_failed", False)
    return profile_store


def _profile(name: str, value: float = 0.1, project_id: str = "ws-1") -> SpeakerProfile:
    return SpeakerProfile(name=name, embedding=_Embedding([value]), project_id=project_id, enrolled_at="now")


def _names_after_restart(store) -> dict[str, list[str]]:
    store._profiles.clear()
    store._load()
    return {project_id: [p.name for p in profiles] for project_id, profiles in store.all_profiles().items()}


def _block_writes(store) -> None:
    # A regular file where the data directory belongs: every write fails with an OSError.
    blocker = store._PROFILES_FILE.parent / "secret-blocker"
    blocker.write_text("")
    store._PROFILES_FILE = blocker / "speakers.json"


@pytest.fixture
def client(store, monkeypatch):
    async def _workspace_exists(*_args) -> None:
        return None

    monkeypatch.setattr(speakers, "require_existing_workspace", _workspace_exists)
    app = FastAPI()
    app.include_router(speakers.router)
    app.add_exception_handler(OctryxError, domain_error_handler)
    app.dependency_overrides[speakers.get_current_admin_user] = lambda: SimpleNamespace(id="admin-1")
    app.dependency_overrides[speakers.get_db] = lambda: None
    return TestClient(app)


def test_a_new_sample_replaces_the_profile_of_the_same_name_and_is_saved(store):
    store.save_profile(_profile("Ada"))
    store.save_profile(_profile("Grace"))
    store.save_profile(_profile("Ada", 0.9))
    assert [(p.name, p.embedding[0]) for p in store.get_enrolled_speakers("ws-1")] == [("Grace", 0.1), ("Ada", 0.9)]
    saved = json.loads(store._PROFILES_FILE.read_text())
    assert [(p["name"], p["embedding"]) for p in saved["ws-1"]] == [("Grace", [0.1]), ("Ada", [0.9])]


def test_removing_a_profile_says_whether_there_was_one(store):
    store.save_profile(_profile("Ada"))
    assert store.remove_profile("ws-2", "Ada") is False
    assert store.remove_profile("ws-1", "Grace") is False
    assert store.remove_profile("ws-1", "Ada") is True
    assert store.get_enrolled_speakers("ws-1") == []


def test_a_removed_profile_stays_removed_after_a_restart_and_the_others_stay(store):
    pytest.importorskip("numpy")
    store.save_profile(_profile("Ada"))
    store.save_profile(_profile("Grace"))
    store.save_profile(_profile("Ada", project_id="ws-2"))
    assert store.remove_profile("ws-1", "Ada") is True
    assert _names_after_restart(store) == {"ws-1": ["Grace"], "ws-2": ["Ada"]}


def test_a_write_that_cannot_start_raises_and_keeps_the_profiles(store):
    store.save_profile(_profile("Ada"))
    _block_writes(store)
    with pytest.raises(OctryxError) as removal:
        store.remove_profile("ws-1", "Ada")
    with pytest.raises(OctryxError):
        store.save_profile(_profile("Grace"))
    assert "secret" not in str(removal.value)
    assert [p.name for p in store.get_enrolled_speakers("ws-1")] == ["Ada"]


def test_an_interrupted_write_leaves_the_saved_file_as_it_was(store, monkeypatch, tmp_path):
    store.save_profile(_profile("Ada"))
    before = store._PROFILES_FILE.read_bytes()

    def _fail(*_args) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", _fail)
    with pytest.raises(OctryxError):
        store.remove_profile("ws-1", "Ada")
    assert store._PROFILES_FILE.read_bytes() == before
    assert list(tmp_path.iterdir()) == [store._PROFILES_FILE]


def _saved(name: str, project_id: str, **changes: object) -> dict[str, object]:
    return {"name": name, "embedding": [0.1], "project_id": project_id, "enrolled_at": "now", **changes}


def _assert_changes_are_refused(store) -> None:
    before = store._PROFILES_FILE.read_bytes()
    for project_id in ("ws-1", "ws-2", "ws-3"):
        with pytest.raises(OctryxError):
            store.remove_profile(project_id, "Ada")
        with pytest.raises(OctryxError):
            store.save_profile(_profile("Eve", project_id=project_id))
    assert store._PROFILES_FILE.read_bytes() == before


@pytest.mark.parametrize(
    "damaged",
    [
        [_saved("Ada", "ws-2"), {"name": "Grace"}],
        [_saved("Ada", "ws-2"), _saved("Grace", "ws-2", embedding=["secret"])],
        [_saved("Ada", "ws-2"), _saved("Grace", "ws-2", embedding=None)],
        [_saved("Ada", "ws-2"), _saved("Grace", "ws-2", embedding=[10**400])],
        [_saved("Ada", "ws-2"), "secret"],
        None,
    ],
    ids=["missing-field", "text-embedding", "no-embedding", "overflow", "not-a-profile", "not-a-list"],
)
def test_a_damaged_workspace_is_left_out_whole_and_blocks_writes_until_repaired(store, caplog, damaged):
    pytest.importorskip("numpy")
    groups = {"ws-1": [_saved("Ada", "ws-1")], "ws-2": damaged, "ws-3": [_saved("Ada", "ws-3")]}
    store._PROFILES_FILE.write_text(json.dumps(groups))
    assert _names_after_restart(store) == {"ws-1": ["Ada"], "ws-3": ["Ada"]}
    assert "secret" not in caplog.text
    _assert_changes_are_refused(store)

    store._PROFILES_FILE.write_text(json.dumps({**groups, "ws-2": [_saved("Grace", "ws-2")]}))
    assert _names_after_restart(store) == {"ws-1": ["Ada"], "ws-2": ["Grace"], "ws-3": ["Ada"]}
    assert store.remove_profile("ws-1", "Ada") is True
    assert _names_after_restart(store) == {"ws-1": [], "ws-2": ["Grace"], "ws-3": ["Ada"]}


@pytest.mark.parametrize("text", ['{"ws-1": [', "[]"], ids=["cut-off", "not-an-object"])
def test_an_unreadable_file_loads_nothing_and_is_never_overwritten(store, text):
    store._PROFILES_FILE.write_text(text)
    assert _names_after_restart(store) == {}
    _assert_changes_are_refused(store)


def test_the_remove_route_reports_success_only_for_a_persisted_removal(client, store):
    store.save_profile(_profile("Ada"))
    saved_file, form = store._PROFILES_FILE, {"name": "Ada", "project_id": "ws-1"}
    _block_writes(store)
    failed = client.request("DELETE", "/api/v1/speakers/remove", data=form)
    assert failed.status_code == 500
    assert "removed" not in failed.text and "secret" not in failed.text
    store._PROFILES_FILE = saved_file
    removed = client.request("DELETE", "/api/v1/speakers/remove", data=form)
    assert (removed.status_code, removed.json()["status"]) == (200, "removed")
    assert json.loads(saved_file.read_text()) == {"ws-1": []}


def test_the_overview_of_all_profiles_is_detached(store):
    store.save_profile(_profile("Ada"))
    store.all_profiles()["ws-1"].clear()
    assert len(store.get_enrolled_speakers("ws-1")) == 1


def test_only_a_command_without_any_name_needs_the_callers_name():
    detect, needs = voice_enrollment.detect_enrollment_command, voice_enrollment.needs_caller_name
    assert needs(detect("register my voice"))
    assert not needs(detect("register my voice", caller_display_name="Ada"))
    assert not needs(detect("register my voice as Grace"))


def test_published_prompt_audio_is_served_under_its_url():
    url = call_audio.publish_temp_audio("https://host", "call-1", b"wav")
    prefix, _, file_id = url.rpartition("/")
    try:
        assert prefix == "https://host/api/v1/teams/calls/call-1/audio/temp"
        assert call_audio.get_temp_audio(file_id) == b"wav"
    finally:
        call_audio._temp_audio.pop(file_id, None)
