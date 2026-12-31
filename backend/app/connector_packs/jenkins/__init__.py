"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("events.alert", "alerts"),
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
        Extension("connections.descriptor", "connection"),
        Extension("workflow.rules", "workflow_rules"),
        Extension("workflow.watch", "workflow_watch"),
    ),
    key="jenkins",
    label="Jenkins",
    order=7,
    preset="app.connector_packs.jenkins.settings:PRESET",
    descriptor="app.services.named_connections.descriptors.ci:JENKINS",
    descriptor_order=13,
    service_only=True,
    tools=((7, "list_jenkins_builds", "app.tools.jenkins_builds:ListJenkinsBuilds"),),
)
