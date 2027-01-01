"""The enrolled voice profiles of each Workspace, held in memory and saved to disk with every change."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ...exceptions.base import OctryxError
from ..error_facts import error_text

if TYPE_CHECKING:
    import numpy as np

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_PROFILES_FILE = Path(__file__).resolve().parent.parent.parent.parent / "data" / "speaker_profiles.json"


@dataclass
class SpeakerProfile:
    name: str
    embedding: np.ndarray  # 256-dim vector
    project_id: str
    enrolled_at: str = ""


class SpeakerProfileStoreError(OctryxError):
    # The change was not saved; the profiles in memory and on disk are as they were before it.
    pass


_profiles: dict[str, list[SpeakerProfile]] = {}  # project_id -> profiles
_load_failed = False  # The file holds profiles that are not in memory, so writing would erase them.


def _write_file(text: str) -> None:
    # Written beside the target and swapped in, so an interrupted write never damages the saved profiles.
    _PROFILES_FILE.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(prefix=f".{_PROFILES_FILE.name}.", suffix=".tmp", dir=_PROFILES_FILE.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, _PROFILES_FILE)
    finally:
        Path(temp_name).unlink(missing_ok=True)


def _replace_workspace_profiles(project_id: str, profiles: list[SpeakerProfile]) -> None:
    # Memory changes only once the file is written, so both always tell the same.
    if _load_failed:
        raise SpeakerProfileStoreError("Not all speaker profiles were loaded, so they cannot be changed")
    data = {
        workspace: [
            {
                "name": p.name,
                "embedding": p.embedding.tolist(),
                "project_id": p.project_id,
                "enrolled_at": p.enrolled_at,
            }
            for p in saved
        ]
        for workspace, saved in {**_profiles, project_id: profiles}.items()
    }
    try:
        _write_file(json.dumps(data, indent=2))
    except OSError as e:
        logger.warning("Failed to persist speaker profiles: %s", error_text("speaker_profiles_persist_failed", e))
        raise SpeakerProfileStoreError("Speaker profiles could not be saved") from None
    _profiles[project_id] = profiles
    logger.info("Persisted %d speaker profiles", sum(len(v) for v in data.values()))


def _parse_profile(saved: dict[str, Any]) -> SpeakerProfile:
    embedding = np.array(saved["embedding"], dtype=np.float32)
    if embedding.ndim != 1:  # numpy turns a null into a single NaN instead of refusing it
        raise ValueError("The embedding is not a vector")
    return SpeakerProfile(
        name=saved["name"],
        embedding=embedding,
        project_id=saved["project_id"],
        enrolled_at=saved.get("enrolled_at", ""),
    )


def _load() -> None:
    global _load_failed
    _load_failed = False
    try:
        if not _PROFILES_FILE.exists():
            return
        groups = json.loads(_PROFILES_FILE.read_text(encoding="utf-8")).items()
    # Unreadable file, damaged JSON or no object at the top: start without voice profiles.
    except (OSError, ValueError, AttributeError) as e:
        _load_failed = True
        logger.warning("Failed to load speaker profiles: %s", error_text("speaker_profiles_load_failed", e))
        return
    for project_id, saved_profiles in groups:
        try:
            _profiles[project_id] = [_parse_profile(saved) for saved in saved_profiles]
        # A damaged entry, or no numpy (AttributeError), leaves out its whole Workspace and no other.
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as e:
            _load_failed = True
            facts = error_text("speaker_profiles_load_failed", e)
            logger.warning("Failed to load the speaker profiles of project %s: %s", project_id, facts)
    logger.info("Loaded %d speaker profiles", sum(len(v) for v in _profiles.values()))


def all_profiles() -> dict[str, list[SpeakerProfile]]:
    return {project_id: list(profiles) for project_id, profiles in _profiles.items()}


def get_enrolled_speakers(project_id: str) -> list[SpeakerProfile]:
    return _profiles.get(project_id, [])


def save_profile(profile: SpeakerProfile) -> None:
    # A new sample replaces the profile of the same name.
    kept = [p for p in _profiles.get(profile.project_id, []) if p.name != profile.name]
    _replace_workspace_profiles(profile.project_id, [*kept, profile])


def remove_profile(project_id: str, name: str) -> bool:
    # True only once the profile is gone from the file too; False when there was none.
    profiles = _profiles.get(project_id, [])
    kept = [p for p in profiles if p.name != name]
    # After a failed load the profile may still be in the file, so "there was none" would be a guess.
    if len(kept) == len(profiles) and not _load_failed:
        return False
    _replace_workspace_profiles(project_id, kept)
    return True


_load()

__all__ = [
    "SpeakerProfile",
    "SpeakerProfileStoreError",
    "all_profiles",
    "get_enrolled_speakers",
    "remove_profile",
    "save_profile",
]
