"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="sonarqube",
    label="SonarQube",
    connection_test="app.services.connector_test.wrappers:test_sonarqube_connection",
    order=13,
    preset="app.connector_packs.sonarqube.settings:PRESET",
    tools=(
        (1048, "get_project_metrics", "app.tools.connectors.sonarqube:GetSonarQubeProjectMetricsTool"),
        (1050, "get_quality_gate", "app.tools.connectors.sonarqube:GetSonarQubeQualityGateTool"),
    ),
)
