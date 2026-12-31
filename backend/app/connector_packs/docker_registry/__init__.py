"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="docker_registry",
    label="Docker Registry / Harbor",
    connection_test="app.services.connector_test.wrappers:test_docker_registry_connection",
    order=31,
    preset="app.connector_packs.docker_registry.settings:PRESET",
    tools=(
        (1006, "list_repositories", "app.tools.connectors.registry:ListDockerRegistryRepositoriesTool"),
        (1007, "list_tags", "app.tools.connectors.registry:ListDockerRegistryTagsTool"),
        (1008, "get_image_vulnerabilities", "app.tools.connectors.registry:GetRegistryImageVulnerabilitiesTool"),
        (1009, "delete_tag", "app.tools.connectors.registry:DeleteRegistryTagTool"),
    ),
)
