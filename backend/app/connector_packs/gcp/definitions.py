"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("database", 0, {
        "list_gcp_cloud_sql_instances": {
            "type": "function",
            "function": {
                "name": "list_gcp_cloud_sql_instances",
                "description": "List Cloud SQL instances",
                "parameters": {
                    "type": "object",
                    "properties": {"project_id": {"type": "string"}, "limit": {"type": "integer"}},
                },
            },
        },
    }),
    ("database", 1, {
        "get_gcp_cloud_sql_metrics": {
            "type": "function",
            "function": {
                "name": "get_gcp_cloud_sql_metrics",
                "description": "Get Cloud Monitoring metrics for Cloud SQL",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "database_id": {"type": "string"},
                        "instance_id": {"type": "string"},
                        "metric_type": {"type": "string"},
                        "hours": {"type": "integer"},
                    },
                    "required": ["database_id"],
                },
            },
        },
    }),
    ("connectors", 43, {
        "list_gcp_projects": {
            "type": "function",
            "function": {
                "name": "list_gcp_projects",
                "description": "List accessible GCP projects",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("connectors", 44, {
        "list_gcp_gke_clusters": {
            "type": "function",
            "function": {
                "name": "list_gcp_gke_clusters",
                "description": "List GKE clusters in the configured GCP project",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("connectors", 45, {
        "list_gcp_compute_instances": {
            "type": "function",
            "function": {
                "name": "list_gcp_compute_instances",
                "description": "List Compute Engine instances",
                "parameters": {
                    "type": "object",
                    "properties": {"project_id": {"type": "string"}, "limit": {"type": "integer"}},
                },
            },
        },
    }),
    ("connectors", 46, {
        "get_gcp_compute_logs": {
            "type": "function",
            "function": {
                "name": "get_gcp_compute_logs",
                "description": "Get Cloud Logging entries for Compute Engine",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "instance_id": {"type": "string"},
                        "query": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("connectors", 47, {
        "list_gcp_cloud_run_services": {
            "type": "function",
            "function": {
                "name": "list_gcp_cloud_run_services",
                "description": "List Cloud Run services",
                "parameters": {
                    "type": "object",
                    "properties": {"project_id": {"type": "string"}, "limit": {"type": "integer"}},
                },
            },
        },
    }),
    ("connectors", 48, {
        "get_gcp_cloud_run_logs": {
            "type": "function",
            "function": {
                "name": "get_gcp_cloud_run_logs",
                "description": "Get Cloud Logging entries for Cloud Run",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "service_name": {"type": "string"},
                        "query": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["service_name"],
                },
            },
        },
    }),
)
