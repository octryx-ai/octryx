"""Descriptions of the Kubernetes tools on the Knowledge MCP."""

from .contract import ProviderTexts

TEXTS = ProviderTexts(subject="cluster", tools={
    "list_k8s_namespaces": "List all namespaces in the Workspace's Kubernetes cluster.",
    "list_k8s_pods": "List the pods of a namespace with status, restarts and age.",
    "get_k8s_deployments": "List the deployments of a namespace with their rollout status.",
    "list_k8s_statefulsets": "List the StatefulSets of a namespace with replicas and ready count.",
    "list_k8s_services": "List the services of a namespace with type, cluster IP, ports and selectors.",
    "list_k8s_ingresses": "List the ingresses of a namespace with hosts, paths and backends.",
    "list_k8s_nodes": "List the cluster nodes with status, roles, capacity and conditions.",
    "get_k8s_events": "Get the Kubernetes events of a namespace, or of one pod in it.",
    "get_k8s_resource_usage": "CPU and memory usage of the pods of a namespace (metrics-server).",
    "describe_k8s_pod": "Describe one pod: conditions, containers, requests/limits and state.",
    "describe_k8s_deployment": "Describe one deployment: strategy, conditions, rollout, replicas.",
    "describe_k8s_node": "Describe one node: conditions, addresses, capacity, allocatable, taints.",
})
