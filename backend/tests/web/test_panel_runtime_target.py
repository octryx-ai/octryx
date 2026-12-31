"""The admin panel's JSON of a runtime target whose provider row is missing."""

from __future__ import annotations

from app.models import ControlPlaneRuntimeTarget
from app.web.panel_payloads import serialize_runtime_target


def test_runtime_target_without_a_provider_is_shown_as_unknown():
    target = ControlPlaneRuntimeTarget(
        id="target-1",
        config_id="config-1",
        provider_id="missing-provider",
        model_id="model-1",
        priority=3,
        is_active=True,
        use_case_tags_json=["chat"],
        capability_tags_json=["tools"],
    )

    assert serialize_runtime_target(target, None) == {
        "id": "target-1",
        "provider_id": "missing-provider",
        "provider_name": "unknown",
        "provider_display_name": "Unknown",
        "model_id": "model-1",
        "supports_tools": None,
        "supports_vision": None,
        "priority": 3,
        "is_active": True,
        "use_case_tags": ["chat"],
        "capability_tags": ["tools"],
        "accepts_temperature": None,
        "temperature_effective": {
            "mode": "driver_managed",
            "value": None,
            "reason": "driver_not_governed",
            "label": "Set by the provider driver",
        },
        "temperature_warning": None,
    }
