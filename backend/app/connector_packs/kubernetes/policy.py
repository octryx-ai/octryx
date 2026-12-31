SUMMARY_TOOLS = {
    "kubernetes": (
        "get_k8s_events",
        "get_pod_logs",
        "list_failed_pods",
        "get_k8s_deployments",
        "list_k8s_namespaces",
        "list_k8s_pods",
        "describe_k8s_pod",
        "list_k8s_services",
        "list_k8s_nodes",
        "get_k8s_configmap",
        "list_k8s_ingresses",
        "get_k8s_resource_usage",
        "describe_k8s_deployment",
        "describe_k8s_node",
        "list_k8s_statefulsets",
        "list_k8s_daemonsets",
        "list_k8s_jobs",
        "list_k8s_cronjobs",
        "list_k8s_pvcs",
        "list_k8s_endpoints",
        "list_k8s_network_policies",
        "list_k8s_hpas",
        "list_k8s_secrets",
    )
}

SATISFIES = {
    "kubernetes": (
        "list_k8s_jobs",
        "get_k8s_configmap",
        "get_k8s_deployments",
        "list_k8s_ingresses",
        "describe_k8s_pod",
        "get_k8s_resource_usage",
        "list_k8s_services",
        "get_pod_logs",
        "list_k8s_cronjobs",
        "list_k8s_network_policies",
        "list_k8s_pods",
        "list_k8s_statefulsets",
        "list_k8s_pvcs",
        "list_k8s_hpas",
        "list_k8s_daemonsets",
        "describe_k8s_deployment",
        "list_failed_pods",
        "list_k8s_nodes",
        "list_k8s_namespaces",
        "describe_k8s_node",
        "list_k8s_secrets",
        "get_k8s_events",
        "list_k8s_endpoints",
    )
}

SUMMARY_DOMAINS = {
    "get_k8s_events": ("kubernetes",),
    "get_pod_logs": ("kubernetes",),
    "list_failed_pods": ("kubernetes",),
    "get_k8s_deployments": ("kubernetes",),
    "list_k8s_namespaces": ("kubernetes",),
    "list_k8s_pods": ("kubernetes",),
    "describe_k8s_pod": ("kubernetes",),
    "list_k8s_services": ("kubernetes",),
    "list_k8s_nodes": ("kubernetes",),
    "get_k8s_configmap": ("kubernetes",),
    "list_k8s_ingresses": ("kubernetes",),
    "get_k8s_resource_usage": ("kubernetes",),
    "describe_k8s_deployment": ("kubernetes",),
    "describe_k8s_node": ("kubernetes",),
    "list_k8s_statefulsets": ("kubernetes",),
    "list_k8s_daemonsets": ("kubernetes",),
    "list_k8s_jobs": ("kubernetes",),
    "list_k8s_cronjobs": ("kubernetes",),
    "list_k8s_pvcs": ("kubernetes",),
    "list_k8s_endpoints": ("kubernetes",),
    "list_k8s_network_policies": ("kubernetes",),
    "list_k8s_hpas": ("kubernetes",),
    "list_k8s_secrets": ("kubernetes",),
}

CONFIG_KEYS = {"kubernetes": ("k8s_api_url", "kubeconfig_path", "k8s_context", "k8s_token", "k8s_token_secret_ref")}
WORKSPACE_TOOL = "run_kubectl"

LABELS = {'kubernetes': 'Kubernetes'}

FAMILIES = {'get_pod_logs': 'kubernetes', 'list_failed_pods': 'kubernetes', 'get_k8s_events': 'kubernetes'}

BREAKER_TERMS = (4, ('k8s', 'kubernetes'))

WORKER_CRITICAL = True

CHECK_KNOWLEDGE_CONNECTION = True
