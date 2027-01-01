"""The core ``run_kubectl`` definition; a Kubernetes provider lists it among its own tools."""

from __future__ import annotations

import copy

KUBECTL_DEFINITIONS: dict[str, dict] = {
    "run_kubectl": {
        "type": "function",
        "function": {
            "name": "run_kubectl",
            "description": "Run kubectl with the configured kubeconfig/context for the active project",
            "parameters": {
                "type": "object",
                "properties": {
                    "args": {
                        "oneOf": [
                            {"type": "string"},
                            {"type": "array", "items": {"type": "string"}},
                        ]
                    },
                    "namespace": {"type": "string"},
                    "timeout_sec": {"type": "integer"},
                },
                "required": ["args"],
            },
        },
    },
}


def get_kubectl_definitions() -> dict[str, dict]:
    return copy.deepcopy(KUBECTL_DEFINITIONS)
