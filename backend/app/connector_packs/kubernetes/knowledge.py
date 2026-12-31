from __future__ import annotations

from pydantic import Field

from app.services.knowledge.ledger.errors import InvalidEvidenceRequestError
from app.services.knowledge.sources.sync.contract import SourceConnector
from app.services.knowledge.sources.sync.kubernetes import KubernetesConnector
from app.services.knowledge.sources.sync.kubernetes_connection import (
    CLUSTER,
    NAMESPACE,
    KubernetesConnection,
    kubernetes_connection,
)
from app.services.knowledge.sources.sync.provider_contract import (
    BuildRequest,
    BuiltInFields,
    ConnectorKind,
    ScopeFields,
)

MAX_NAMESPACES = 50


def _kubernetes(request: BuildRequest) -> SourceConnector:
    scope = request.scope
    return KubernetesConnector(
        request.connection,
        cluster=str(scope.get("cluster") or ""),
        namespaces=tuple(scope.get("namespaces") or ()),
        transport=request.transport,
    )


def _configure(fields: BuiltInFields) -> ScopeFields:
    cluster, namespaces = fields.get("cluster"), fields.get("namespaces")
    if type(cluster) is not str or not CLUSTER.fullmatch(cluster.strip()):
        raise InvalidEvidenceRequestError()
    names: tuple[str, ...] = ()
    if namespaces not in (None, []):
        if not isinstance(namespaces, list) or len(namespaces) > MAX_NAMESPACES:
            raise InvalidEvidenceRequestError()
        if not all(type(item) is str and NAMESPACE.fullmatch(item.strip()) for item in namespaces):
            raise InvalidEvidenceRequestError()
        names = tuple(dict.fromkeys(item.strip() for item in namespaces))
    return ScopeFields({"cluster": cluster.strip(), "namespaces": list(names)})


def _items(scope: dict) -> tuple[str, ...]:
    return (str(scope.get("cluster") or ""),)


def _within(scope: dict, connection: KubernetesConnection) -> bool:
    # Every configured namespace inside the connection's own namespaces (all, when it names none).
    allowed = connection.allowed_namespaces
    return allowed is None or set(scope.get("namespaces") or ()) <= allowed


KIND = ConnectorKind(
    "kubernetes",
    _kubernetes,
    pinnable=True,
    fields={
        # The cluster (a named connection's binding) and optionally some of its namespaces.
        "cluster": (str | None, Field(default=None, max_length=128)),
        "namespaces": (list[str] | None, Field(default=None, max_length=MAX_NAMESPACES)),
    },
    configure=_configure,
    connect=kubernetes_connection,  # only the API path: never a kubeconfig or the pod's own service account
    items=_items,
    within=_within,
)
