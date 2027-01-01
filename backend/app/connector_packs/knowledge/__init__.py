"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("events.normalize", "events"),
    ),
    key="knowledge",
    label="Knowledge",
    events="app.connector_packs.knowledge.events:normalize",
)
