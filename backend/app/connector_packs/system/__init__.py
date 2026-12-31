"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("connections.settings", "settings"),
    ),
    key="system",
    label="System",
    order=35,
    preset="app.connector_packs.system.settings:PRESET",
)
