"""Provider-specific target names for write-plan confirmation."""

from . import provider_modules

WRITE_TARGETS = {
    kind: params for policy in provider_modules("policy", point="tools.policy").values()
    for kind, params in getattr(policy, "WRITE_TARGETS", {}).items()
}
