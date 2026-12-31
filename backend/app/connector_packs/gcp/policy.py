"""Provider activation and tool policy metadata."""

ALIASES = {"gcp": ("gcp", "google-cloud", "google_cloud")}

CONFIG_KEYS = {
    "gcp": ("gcp_enabled", "gcp_project_id", "gcp_credentials_ref", "gcp_access_token", "gcp_allowed_services")
}

OWNERS = {
    "list_gcp_projects": "gcp",
    "list_gcp_gke_clusters": "gcp",
    "list_gcp_compute_instances": "gcp",
    "get_gcp_compute_logs": "gcp",
    "list_gcp_cloud_run_services": "gcp",
    "get_gcp_cloud_run_logs": "gcp",
    "get_gcp_cloud_sql_metrics": "gcp",
    "list_gcp_cloud_sql_instances": "gcp",
}

SHARED_TOOLS = ("get_gcp_cloud_sql_metrics", "list_gcp_cloud_sql_instances")

LIST_FIELDS = {"gcp_allowed_services": ()}

LABELS = {'gcp': 'Google Cloud'}

BREAKER_TERMS = (16, ('gcp',))
