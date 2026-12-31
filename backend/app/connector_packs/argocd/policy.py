"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {"argocd": ("argocd_url", "argocd_token", "argocd_allowed_applications")}

OWNERS = {
    "get_app_status": "argocd",
    "get_rollout_status": "argocd",
    "list_apps": "argocd",
    "list_events": "argocd",
    "rollback_app": "argocd",
    "sync_app": "argocd",
}

SHARED_TOOLS = ("get_app_status", "get_rollout_status", "list_apps", "list_events", "rollback_app", "sync_app")

WRITES = ("rollback_app", "sync_app")

LIST_FIELDS = {"argocd_allowed_applications": ()}

LABELS = {'argocd': 'Argo CD'}
