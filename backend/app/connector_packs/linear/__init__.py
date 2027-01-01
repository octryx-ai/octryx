"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="linear",
    label="Linear",
    connection_test="app.services.connector_test.wrappers:test_linear_connection",
    order=33,
    preset="app.connector_packs.linear.settings:PRESET",
    tools=(
        (1064, "create_issue", "app.tools.connectors.linear:CreateLinearIssueTool"),
        (1065, "update_issue", "app.tools.connectors.linear:UpdateLinearIssueTool"),
    ),
)
