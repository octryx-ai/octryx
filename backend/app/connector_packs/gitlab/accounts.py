"""The account GitLab names people by: their username."""

from app.services.linked_accounts.offer import USERNAME, Platform, WorkSource

PLATFORMS = (
    Platform(
        key="gitlab",
        label="GitLab",
        identifier=USERNAME,
        description="Your GitLab username.",
        order=4,
        work=WorkSource("gitlab", "gitlab", "search_gitlab_users"),
        scm_provider="gitlab",
    ),
)
