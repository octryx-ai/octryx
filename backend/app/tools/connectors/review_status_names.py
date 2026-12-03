"""The names a pull request's statuses go by on GitLab and Bitbucket: the review's own, and one per agent check (the
context the caller names), so a check's status never takes the review's slot."""

from __future__ import annotations

import hashlib

REVIEW_CONTEXT = "octryx/review"
REVIEW_KEY = "octryx-review"
BITBUCKET_MAX_KEY = 40


def gitlab_name(context: str) -> str:
    return REVIEW_KEY if not context or context == REVIEW_CONTEXT else context[:255]


def bitbucket_key(context: str) -> str:
    # Bitbucket keys hold 40 characters: a check's context is kept in the status name and keyed by its hash.
    if not context or context == REVIEW_CONTEXT:
        return REVIEW_KEY
    return f"octryx-ck-{hashlib.sha256(context.encode()).hexdigest()[:16]}"


__all__ = ["BITBUCKET_MAX_KEY", "REVIEW_CONTEXT", "REVIEW_KEY", "bitbucket_key", "gitlab_name"]
