"""The lower gateway contracts load without the platform, own their names, and the gateway uses the same objects."""

from __future__ import annotations

import ast
import importlib
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

LEAF_MODULES = (
    "app.services.model_cost.contract",
    "app.services.model_cost.pricing",
    "app.services.model_dispatch.owner_record",
    "app.services.model_dispatch.owners",
    "app.services.model_dispatch.turn",
    "app.services.model_access.policy",
    "app.services.model_access.stored_types",
    "app.services.model_access.submitted_policy",
    "app.services.gateway_contract.alias_entry",
    "app.services.gateway_contract.driver",
    "app.services.gateway_contract.errors",
    "app.services.gateway_contract.refusals",
    "app.services.gateway_contract.upstream_detail",
    "app.services.data_policy_contract",
    "app.services.secret_scan",
)
# Everything of the platform a leaf may pull in, itself free of imports back into the services.
ALLOWED_PREFIXES = (
    "app.services.model_cost",
    "app.services.model_dispatch",
    "app.services.model_access",
    "app.services.gateway_contract",
    "app.services.data_policy_contract",
    "app.services.secret_scan",
    "app.services.redaction_policy",
    "app.agent.contracts",
    "app.runtime_limits",
    "app.secret_text",
)
ALLOWED_PARENTS = {"app", "app.agent", "app.services"}

GATEWAY = "app.services.model_gateway"
# Former gateway module -> its owner and the public names callers had there. The path is gone, the names are not.
MOVED = {
    f"{GATEWAY}.cost_contract": ("app.services.model_cost.contract", (
        "COST_CONTRACT_DENIAL_MALFORMED", "COST_CONTRACT_DENIAL_PRICING_INVALID", "COST_CONTRACT_DENIAL_SOURCE_UNKNOWN",
        "COST_CONTRACT_PAYLOAD_KEY", "COST_SOURCES", "COST_SOURCE_CATALOG_PRICING", "COST_SOURCE_GATEWAY_REPORTED",
        "COST_SOURCE_GOVERNED_FREE", "COST_STATUS_CATALOG_PRICING", "COST_STATUS_CATALOG_PRICING_UNPRICED",
        "COST_STATUS_GATEWAY_NOT_REPORTED", "COST_STATUS_GATEWAY_REPORTED", "COST_STATUS_GOVERNED_FREE",
        "COST_STATUS_GOVERNED_FREE_VIOLATION", "COST_STATUS_SOURCE_UNKNOWN", "GOVERNED_COST_SOURCE_DRIVER",
        "USAGE_COST_SOURCE_KEY", "GovernedCostResolution", "governed_cost_source_is_trusted", "parse_reported_cost",
        "resolve_governed_usage_cost",
    )),
    f"{GATEWAY}.cost_contract_pricing": ("app.services.model_cost.pricing", (
        "ModelPricingUpdate", "apply_model_pricing_update", "build_cost_contract_payload",
        "resolve_cost_contract_pricing", "resolve_model_pricing_update",
    )),
    f"{GATEWAY}.turn": ("app.services.model_dispatch.turn", (
        "MAX_MODEL_ATTEMPTS", "ModelTurn", "TurnAllowance", "current_turn", "model_turn", "turn_allowance",
    )),
    f"{GATEWAY}.dispatch_owners": ("app.services.model_dispatch.owners", (
        "DISPATCH_OWNERS", "DISPATCH_OWNER_MODULES", "dispatch_owner", "owners_for_mode",
    )),
    f"{GATEWAY}.dispatch_owner_record": ("app.services.model_dispatch.owner_record", (
        "DISPATCH_MODES", "DISPATCH_MODE_ADMITTED", "DISPATCH_MODE_AUTHORITY", "DISPATCH_MODE_CATALOG_ONLY",
        "DispatchOwner",
    )),
    f"{GATEWAY}.litellm.policy": ("app.services.model_access.policy", (
        "DEFAULT_MODEL_POLICY", "MODEL_POLICY_CONFIG_KEY", "POLICY_REASON_ALLOW_ALL",
        "POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED", "POLICY_REASON_CONTEXT_UNVERIFIABLE",
        "POLICY_REASON_EXPLICIT_ALLOW", "POLICY_REASON_EXPLICIT_DENY", "POLICY_REASON_MISSING_ALIAS",
        "POLICY_REASON_NOT_GRANTED", "ModelAliasAccessDecision", "effective_model_policy",
        "model_alias_access_decision", "stored_aliases",
    )),
    f"{GATEWAY}.litellm.submitted_policy": ("app.services.model_access.submitted_policy", (
        "ERROR_MODEL_POLICY_INVALID", "ModelPolicyShapeError", "submitted_model_policy",
    )),
    f"{GATEWAY}.litellm.admission_types": ("app.services.model_access.stored_types", (
        "AdmissionDenial", "DenialEvidence", "StoredModelPolicy",
    )),
    f"{GATEWAY}.litellm.errors": ("app.services.gateway_contract.errors", (
        "GATEWAY_STATES", "GATEWAY_STATE_ALIAS_DENIED", "GATEWAY_STATE_CAPABILITY_NOT_PROVEN",
        "GATEWAY_STATE_CONFIGURATION_INVALID", "GATEWAY_STATE_CONTENT_POLICY_DENIED", "GATEWAY_STATE_CONTEXT_PRESSURE",
        "GATEWAY_STATE_DATA_POLICY_DENIED", "GATEWAY_STATE_ENDPOINT_DENIED", "GATEWAY_STATE_FALLBACK_VIOLATION",
        "GATEWAY_STATE_RATE_LIMITED", "GATEWAY_STATE_REQUEST_REJECTED", "GATEWAY_STATE_RESPONSE_CONTRACT_VIOLATION",
        "GATEWAY_STATE_TIMEOUT", "GATEWAY_STATE_UNAUTHORIZED", "GATEWAY_STATE_UNAVAILABLE", "GATEWAY_STATE_UNREACHABLE",
        "GATEWAY_STATE_VIRTUAL_KEY_MISSING", "LiteLLMGatewayError", "gateway_state_for_status",
        "gateway_transport_error", "normalize_denial_reason",
    )),
    f"{GATEWAY}.litellm.upstream_detail": ("app.services.gateway_contract.upstream_detail", (
        "MAX_DETAIL_CHARS", "sanitize_detail", "upstream_error_detail",
    )),
    f"{GATEWAY}.inbound.secret_scan": ("app.services.secret_scan", (
        "contains_secret", "secret_kinds", "secret_spans",
    )),
}
SHARED_NAMES = {
    (f"{GATEWAY}.inbound.refusals", "app.services.gateway_contract.refusals"): (
        "ANTHROPIC_ERROR_TYPES", "InboundRefusal", "REASON_SECRET_DETECTED", "error_type_for_status", "refusal",
    ),
    ("app.services.gateway_contract.alias_catalog", "app.services.gateway_contract.alias_entry"): (
        "AliasAdmission", "AliasCostContract", "AliasEntry", "GATEWAY_CAPABILITIES", "gateway_config_section",
    ),
    (f"{GATEWAY}.litellm.runtime_admission", "app.services.gateway_contract.driver"): (
        "LITELLM_GATEWAY_DRIVER", "runtime_uses_gateway_driver",
    ),
    (f"{GATEWAY}.data_policy.classification", "app.services.data_policy_contract"): (
        "DATA_POLICY_CONFIG_KEY", "DENIAL_WORKSPACE_CLASS_MISSING", "declared_classification",
        "normalized_classification",
    ),
    (f"{GATEWAY}.inbound.seat_transcript", "app.services.model_cost.contract"): ("SEAT_COST_SOURCE",),
}


def _platform_modules_loaded_by(module: str) -> set[str]:
    script = f"import sys, {module}\nprint('\\n'.join(n for n in sys.modules if n.split('.')[0] == 'app'))"
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=False, timeout=60)
    assert result.returncode == 0, result.stderr
    return set(result.stdout.split())


def _names_defined_in(module: ModuleType) -> set[str]:
    # Top-level definitions and assignments only: an imported name is served, not owned.
    defined: set[str] = set()
    for node in ast.parse(Path(module.__file__).read_text(encoding="utf-8")).body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            defined.add(node.name)
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            defined.update(target.id for target in targets if isinstance(target, ast.Name))
    return defined


@pytest.mark.parametrize("module", LEAF_MODULES)
def test_a_leaf_contract_loads_nothing_but_leaves(module):
    foreign = {
        name for name in _platform_modules_loaded_by(module) - ALLOWED_PARENTS
        if not any(name == prefix or name.startswith(f"{prefix}.") for prefix in ALLOWED_PREFIXES)
    }
    assert foreign == set()


@pytest.mark.parametrize("former_path", MOVED)
def test_a_moved_gateway_module_leaves_no_forwarder(former_path):
    with pytest.raises(ModuleNotFoundError) as missing:
        importlib.import_module(former_path)
    assert missing.value.name == former_path  # the module itself is gone, not something it imports


@pytest.mark.parametrize(("owner_path", "names"), MOVED.values(), ids=[owner for owner, _ in MOVED.values()])
def test_the_owner_defines_every_name_the_gateway_module_had(owner_path, names):
    owner = importlib.import_module(owner_path)
    assert set(names) - _names_defined_in(owner) == set()
    assert set(names) - set(getattr(owner, "__all__", names)) == set()


@pytest.mark.parametrize(("paths", "names"), SHARED_NAMES.items())
def test_a_partly_shared_module_serves_the_leaf_objects(paths, names):
    gateway, leaf = (importlib.import_module(path) for path in paths)
    for name in names:
        assert getattr(gateway, name) is getattr(leaf, name), name


def test_the_refusal_states_are_the_words_of_the_agent_gateway_contract():
    from app.services.gateway_contract import agent as contract
    from app.services.gateway_contract import refusals

    for name in ("STATE_DENIED", "STATE_NEEDS_CONFIGURATION", "STATE_UNAUTHORIZED"):
        assert getattr(refusals, name) == getattr(contract, name)
