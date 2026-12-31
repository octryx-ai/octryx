"""When a Workspace's cluster may be read over MCP: only with its own API URL and token."""

from typing import Any

from ...tools.visibility import connector_activation_decision
from .contract import DEACTIVATED, NOT_CONFIGURED, ProviderAccess, has_content

CONNECTION_KEYS = ("k8s_api_url", "kubeconfig_path", "k8s_context", "k8s_use_kubectl")
# Any of these sends the chat class down the kubectl path, on the host's kubeconfig (``_should_use_kubectl``).
KUBECTL_KEYS = ("kubeconfig_path", "k8s_context", "k8s_use_kubectl")
CREDENTIALS_REQUIRED = "kubernetes_credentials_required"


def activation(config: dict[str, Any]) -> str | None:
    _active, reason, _evidence = connector_activation_decision("kubernetes", config)
    if reason == DEACTIVATED:
        return DEACTIVATED
    if not any(has_content(config.get(key)) for key in CONNECTION_KEYS):
        return NOT_CONFIGURED
    own_api = has_content(config.get("k8s_api_url")) and has_content(config.get("k8s_token"))
    kubectl = any(has_content(config.get(key)) for key in KUBECTL_KEYS)
    if not own_api or kubectl:
        return CREDENTIALS_REQUIRED  # never the host's kubeconfig or the platform pod's own service-account token
    return None


ACCESS = ProviderAccess(
    activation=activation,
    refusals={CREDENTIALS_REQUIRED: "Kubernetes over MCP needs this Workspace's own k8s_api_url and k8s_token, "
                                    "without kubeconfig or kubectl."},
    never_served=frozenset({"get_pod_logs", "get_k8s_configmap", "list_k8s_secrets"}),
)
