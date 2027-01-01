"""A content refusal of a model call: the typed error the runtime chain, the turn and the callers read."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.agent.contracts.runtime_errors import RUNTIME_ERROR_CONTENT_POLICY_DENIED, ProviderRuntimeError


class ContentPolicyRefusedError(ProviderRuntimeError):
    def __init__(self, policies: tuple[str, ...], content_notice: Mapping[str, Any]) -> None:
        self.policies = tuple(policies)
        self.content_notice = dict(content_notice)
        super().__init__("Content policy refused the request: " + ", ".join(self.policies),
                         error_class=RUNTIME_ERROR_CONTENT_POLICY_DENIED)


__all__ = ["ContentPolicyRefusedError"]
