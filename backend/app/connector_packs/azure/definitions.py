"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("connectors", 35, {
        "list_azure_resource_groups": {
            "type": "function",
            "function": {
                "name": "list_azure_resource_groups",
                "description": "List Azure resource groups in configured subscriptions",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("connectors", 36, {
        "list_azure_aks_clusters": {
            "type": "function",
            "function": {
                "name": "list_azure_aks_clusters",
                "description": "List AKS clusters in configured Azure subscriptions",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("connectors", 37, {
        "list_azure_vms": {
            "type": "function",
            "function": {
                "name": "list_azure_vms",
                "description": "List Azure virtual machines",
                "parameters": {"type": "object", "properties": {"limit": {"type": "integer"}}},
            },
        },
    }),
    ("connectors", 38, {
        "start_azure_vm": {
            "type": "function",
            "function": {
                "name": "start_azure_vm",
                "description": "Start an Azure VM with approval",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "subscription_id": {"type": "string"},
                        "resource_group": {"type": "string"},
                        "vm_name": {"type": "string"},
                    },
                    "required": ["subscription_id", "resource_group", "vm_name"],
                },
            },
        },
    }),
    ("connectors", 39, {
        "stop_azure_vm": {
            "type": "function",
            "function": {
                "name": "stop_azure_vm",
                "description": "Stop an Azure VM with approval",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "subscription_id": {"type": "string"},
                        "resource_group": {"type": "string"},
                        "vm_name": {"type": "string"},
                    },
                    "required": ["subscription_id", "resource_group", "vm_name"],
                },
            },
        },
    }),
    ("connectors", 40, {
        "get_azure_monitor_alerts": {
            "type": "function",
            "function": {
                "name": "get_azure_monitor_alerts",
                "description": "Get Azure Monitor alerts",
                "parameters": {"type": "object", "properties": {"limit": {"type": "integer"}}},
            },
        },
    }),
    ("connectors", 41, {
        "get_azure_monitor_metrics": {
            "type": "function",
            "function": {
                "name": "get_azure_monitor_metrics",
                "description": "Get Azure Monitor metrics for a resource",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "resource_id": {"type": "string"},
                        "metric_name": {"type": "string"},
                        "metric_names": {"type": "array", "items": {"type": "string"}},
                        "timespan": {"type": "string"},
                    },
                    "required": ["resource_id"],
                },
            },
        },
    }),
    ("connectors", 42, {
        "get_azure_cost": {
            "type": "function",
            "function": {
                "name": "get_azure_cost",
                "description": "Get Azure cost management data",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "subscription_id": {"type": "string"},
                        "timeframe": {"type": "string"},
                        "granularity": {"type": "string"},
                    },
                },
            },
        },
    }),
)
