"""Activation evidence is contributed exclusively by installed providers."""

from app.connector_registry import provider_modules, providers


def _entries(field):
    for policy in provider_modules("policy", point="tools.policy").values():
        yield from getattr(policy, field, {}).items()


CONNECTOR_ALIASES = {name: set(values) for name, values in _entries("ALIASES")}
COMPOSITE_CONNECTOR_MEMBERS = {
    key: tuple(name for name in members if name in providers()) for key, members in _entries("MEMBERS")
}
CONNECTOR_CONFIG_KEYS = dict(_entries("CONFIG_KEYS"))
for key, members in _entries("MEMBERS"):
    if key in CONNECTOR_CONFIG_KEYS and set(members) != set(COMPOSITE_CONNECTOR_MEMBERS[key]):
        # Only a configured, installed member can activate a partially installed composite.
        del CONNECTOR_CONFIG_KEYS[key]

__all__ = ["COMPOSITE_CONNECTOR_MEMBERS", "CONNECTOR_ALIASES", "CONNECTOR_CONFIG_KEYS"]
