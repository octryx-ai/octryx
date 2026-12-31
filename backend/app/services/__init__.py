"""Host composition for services. Local modules must not load optional providers."""

from functools import cache


class _ServicePaths:
    def __init__(self, local):
        self.local = local

    def __iter__(self):
        # PathFinder stops on a local hit. Only a missing service needs adapter discovery.
        yield from self.local
        yield from _installed_paths()


@cache
def _installed_paths():
    from app.connector_registry import provider_paths

    return tuple(provider_paths(__name__))


__path__ = _ServicePaths(__path__)


def service_extensions(point: str, component: str = ""):
    from app.connector_registry import provider_modules

    return provider_modules(component, point=point)
