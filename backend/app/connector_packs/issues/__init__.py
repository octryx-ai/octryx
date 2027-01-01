"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
    ),
    requires_any=("linear", "sonarqube"),
    key="issues",
    label="Issues",
    tools=((1049, "list_issues", "app.tools.connectors.issues:ListSonarQubeIssuesTool"),),
)
