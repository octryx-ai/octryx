"""HTTP contract shared by installed knowledge source routers."""

from ._knowledge_connector_http import (
    ConnectorConfigBody,
    authorize_source,
    invalid_source_field,
    require_connector,
    secret_value,
    source_refusal,
    submitted_config,
)
from ._knowledge_evidence_http import evidence_http_error

__all__ = [
    "ConnectorConfigBody", "authorize_source", "evidence_http_error", "invalid_source_field",
    "require_connector", "secret_value", "source_refusal", "submitted_config",
]
