PRESET = {
    "label": "Helm",
    "description": (
        'Native Helm CLI connector for release inspection, dry-runs and approval-gated upgrades '
        'or rollbacks.'
    ),
    "fields": [
        "helm_binary",
        "helm_workspace_root",
        "helm_kubeconfig",
        "helm_namespace",
        "helm_allowed_namespaces",
        "helm_allowed_releases",
        "helm_allowed_charts",
        "helm_chart",
    ],
    "secret_fields": [],
    "tools": [
        {"name": "list_releases", "description": "List Helm releases"},
        {"name": "get_status", "description": "Get Helm release status"},
        {"name": "get_history", "description": "Get Helm release history"},
        {"name": "upgrade", "description": "Upgrade or install a Helm release"},
        {"name": "rollback", "description": "Rollback a Helm release"},
    ],
    "example": {
        "helm_binary": "helm",
        "helm_workspace_root": ".",
        "helm_namespace": "sample-app",
        "helm_allowed_namespaces": ["sample-app", "staging"],
        "helm_allowed_releases": ["sample-api"],
        "helm_allowed_charts": ["./charts/sample-api"],
        "helm_chart": "./charts/sample-api",
    },
}
