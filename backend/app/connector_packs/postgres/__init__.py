"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("connections.settings", "settings"),
    ),
    key="postgres",
    label="Postgres",
    order=9,
    preset="app.connector_packs.postgres.settings:PRESET",
)
