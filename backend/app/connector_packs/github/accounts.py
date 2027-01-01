"""The account GitHub names people by: their login."""

from app.services.linked_accounts.offer import USERNAME, Platform, WorkSource

PLATFORMS = (
    Platform(
        key="github",
        label="GitHub",
        identifier=USERNAME,
        description="Your GitHub login.",
        order=3,
        work=WorkSource("github", "github", "search_github_users"),
        scm_provider="github",
    ),
)
