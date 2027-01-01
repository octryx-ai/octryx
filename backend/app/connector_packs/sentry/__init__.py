"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

# Inbound alerts only: no connection, tool or preset.
PROVIDER = Provider(
    extensions=(
        Extension("events.alert", "alerts"),
    ),
    key="sentry", label="Sentry",
)
