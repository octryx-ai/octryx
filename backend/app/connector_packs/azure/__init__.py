"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
        Extension("connections.descriptor", "connection"),
    ),
    key="azure",
    label="Azure",
    connection_test="app.services.connector_test.wrappers:test_azure_connection",
    session_test=True,
    order=21,
    preset="app.connector_packs.azure.settings:PRESET",
    descriptor="app.services.named_connections.descriptors.cloud:AZURE",
    descriptor_order=11,
    tools=(
        (1165, "list_azure_resource_groups", "app.tools.connectors.azure:ListAzureResourceGroupsTool"),
        (1166, "list_azure_aks_clusters", "app.tools.connectors.azure:ListAzureAksClustersTool"),
        (1167, "list_azure_vms", "app.tools.connectors.azure:ListAzureVirtualMachinesTool"),
        (1168, "start_azure_vm", "app.tools.connectors.azure:StartAzureVirtualMachineTool"),
        (1169, "stop_azure_vm", "app.tools.connectors.azure:StopAzureVirtualMachineTool"),
        (1170, "get_azure_monitor_alerts", "app.tools.connectors.azure:GetAzureMonitorAlertsTool"),
        (1171, "get_azure_monitor_metrics", "app.tools.connectors.azure:GetAzureMonitorMetricsTool"),
        (1172, "get_azure_cost", "app.tools.connectors.azure:GetAzureCostTool"),
    ),
)
