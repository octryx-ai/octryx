"""Settings contributed by installed providers."""

from octryx_connectors.provider import resolve

from app.connector_registry import provider_modules, providers


def _installed_presets():
    settings = provider_modules(point="connections.settings")
    return {
        p.key: settings[p.key].PRESET if p.key in settings else resolve(p.preset)
        for p in providers().values()
        if p.key in settings or (p.preset and not p.extensions)
    }


TOOL_CONFIG_PRESETS = _installed_presets()
