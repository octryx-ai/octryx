"""Read-only overview of the voice enrollments: who is enrolled and which calls are enrolling somebody."""

from __future__ import annotations

from dataclasses import dataclass

from . import profile_store, voice_enrollment

__all__ = ["ActiveEnrollment", "EnrolledSpeaker", "active_enrollments", "enrolled_speakers"]


@dataclass(frozen=True, slots=True)
class EnrolledSpeaker:
    name: str
    project_id: str
    enrolled_at: str
    embedding_dim: int


@dataclass(frozen=True, slots=True)
class ActiveEnrollment:
    speaker_name: str
    state: str
    project_id: str


def enrolled_speakers() -> list[EnrolledSpeaker]:
    # Only the size of the voice embedding is handed out, never the embedding itself.
    return [
        EnrolledSpeaker(
            name=profile.name,
            project_id=project_id,
            enrolled_at=profile.enrolled_at,
            embedding_dim=len(profile.embedding) if profile.embedding is not None else 0,
        )
        for project_id, profiles in profile_store.all_profiles().items()
        for profile in profiles
    ]


def active_enrollments() -> dict[str, ActiveEnrollment]:
    return {
        call_id: ActiveEnrollment(
            speaker_name=session.speaker_name, state=session.state.name, project_id=session.project_id
        )
        for call_id, session in voice_enrollment._enrollment_sessions.items()
    }
