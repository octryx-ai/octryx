"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("knowledge.source", "knowledge"),
    ),
    key="git_repository",
    label="Git repository",
    knowledge_order=4,
)
