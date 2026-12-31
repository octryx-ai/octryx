PRESET = {
    "label": "ArgoCD",
    "description": "ArgoCD API endpoint and token for deployment status, sync and rollback operations.",
    "fields": ["argocd_url", "argocd_token", "argocd_allowed_applications"],
    "secret_fields": ["argocd_token"],
    "tools": [
        {"name": "list_apps", "description": "List ArgoCD applications"},
        {"name": "get_app_status", "description": "Read sync and health status of one app"},
        {"name": "sync_app", "description": "Trigger an ArgoCD sync"},
        {"name": "get_rollout_status", "description": "Inspect rollout and operation state"},
        {"name": "rollback_app", "description": "Rollback an ArgoCD application"},
        {"name": "list_events", "description": "List recent ArgoCD events for an app"},
    ],
    "example": {
        "argocd_url": "https://argocd.example.com",
        "argocd_token": "argocd-api-token",
        "argocd_allowed_applications": ["sample-api", "sample-worker"],
    },
}
