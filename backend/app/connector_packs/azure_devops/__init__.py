"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="azure_devops",
    label="Azure DevOps",
    connection_test="app.services.connector_test.wrappers:test_azure_devops_connection",
    order=34,
    preset="app.connector_packs.azure_devops.settings:PRESET",
    tools=(
        (1062, "list_work_items", "app.tools.connectors.azure_devops:ListAzureDevOpsWorkItemsTool"),
        (1063, "list_pipelines", "app.tools.connectors.azure_devops:ListAzureDevOpsPipelinesTool"),
    ),
)
