from app.connector_packs.settings import _cloud_tools

PRESET = {
    "label": "GCP",
    "description": (
        'Google Cloud project and service account configuration for Compute Engine, Cloud SQL, '
        'Cloud Run, Logging, Monitoring and GKE workflows.'
    ),
    "fields": [
        "gcp_project_id",
        "gcp_region",
        "gcp_service_account_json",
        "gcp_access_token",
        "gcp_allowed_services",
        "gcp_web_url",
    ],
    "secret_fields": ["gcp_service_account_json", "gcp_access_token"],
    "tools": _cloud_tools("gcp"),
    "example": {
        "gcp_project_id": "sample-prod",
        "gcp_region": "europe-west3",
        "gcp_service_account_json": '{"type":"service_account"}',
        "gcp_allowed_services": [],
        # The console base; links add ?project=; optional, enables source links.
        "gcp_web_url": "https://console.cloud.google.com",
    },
}
