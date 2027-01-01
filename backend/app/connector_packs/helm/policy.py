"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {
    "helm": (
        "helm_binary",
        "helm_workspace_root",
        "helm_kubeconfig",
        "helm_namespace",
        "helm_allowed_namespaces",
        "helm_allowed_releases",
        "helm_allowed_charts",
        "helm_chart",
    )
}

OWNERS = {"get_history": "helm", "get_status": "helm", "list_releases": "helm", "rollback": "helm", "upgrade": "helm"}

SHARED_TOOLS = ("get_history", "get_status", "list_releases", "rollback", "upgrade")

WRITES = ("rollback", "upgrade")

LABELS = {'helm': 'Helm'}
