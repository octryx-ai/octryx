"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="snyk",
    label="Snyk",
    connection_test="app.services.connector_test.wrappers:test_snyk_connection",
    order=27,
    preset="app.connector_packs.snyk.settings:PRESET",
    tools=(
        (1051, "list_vulnerabilities", "app.tools.connectors.snyk:ListSnykVulnerabilitiesTool"),
        (1052, "get_severity", "app.tools.connectors.snyk:GetSnykSeverityTool"),
        (1053, "get_fix_advice", "app.tools.connectors.snyk:GetSnykFixAdviceTool"),
    ),
)
