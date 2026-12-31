"""Provider activation and tool policy metadata."""

ALIASES = {"azure": ("azure", "microsoft-azure", "microsoft_azure")}

CONFIG_KEYS = {
    "azure": (
        "azure_enabled",
        "azure_tenant_id",
        "azure_subscription_id",
        "azure_subscription_ids",
        "azure_client_id",
        "azure_access_token",
        "azure_resource_group",
    )
}

OWNERS = {
    "list_azure_resource_groups": "azure",
    "list_azure_aks_clusters": "azure",
    "list_azure_vms": "azure",
    "start_azure_vm": "azure",
    "stop_azure_vm": "azure",
    "get_azure_monitor_alerts": "azure",
    "get_azure_monitor_metrics": "azure",
    "get_azure_cost": "azure",
}

WRITES = ("start_azure_vm", "stop_azure_vm")

LIST_FIELDS = {"azure_subscription_ids": ()}

LABELS = {'azure': 'Azure'}

BREAKER_TERMS = (15, ('azure',))
