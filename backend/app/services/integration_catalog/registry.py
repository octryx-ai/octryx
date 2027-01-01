"""The integrations this host trusts: the built-in ones and those an entry point installs at first boot."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Final

from octryx_plugins.integrations import IntegrationCatalog, IntegrationManifest
from octryx_review.engine import ReviewCheck

from .builtins import CONFLICT_MARKERS, TRAILING_WHITESPACE, ConflictMarkers, TrailingWhitespace
from .errors import CatalogError, integration_unavailable

logger = logging.getLogger(__name__)

REVIEW_CHECK: Final = "review.check"
REVIEW_DIFF_READ: Final = "review.diff.read"
HEALTH_READY: Final = "ready"
HEALTH_UNAVAILABLE: Final = "unavailable"


# Trusted host code behind one manifest. The error texts of its callables never leave this module.
@dataclass(frozen=True, slots=True)
class IntegrationProvider:
    manifest: IntegrationManifest
    review_check: Callable[[dict[str, Any]], ReviewCheck] | None = None
    # Raises ValueError for values the manifest cannot rule out.
    check_settings: Callable[[dict[str, Any]], None] | None = None
    # A quick local check without network access: it runs for every catalog read and every review.
    is_ready: Callable[[dict[str, Any]], bool] | None = None

    def __post_init__(self) -> None:
        declared = REVIEW_CHECK in self.manifest.capabilities
        if declared != (self.review_check is not None):
            raise ValueError(f"Integration '{self.manifest.key}' must declare {REVIEW_CHECK} only with a check.")
        if declared and REVIEW_DIFF_READ not in self.manifest.permissions:
            raise ValueError(f"Integration '{self.manifest.key}' reads the diff and must ask for {REVIEW_DIFF_READ}.")


_BUILT_IN = (
    IntegrationProvider(CONFLICT_MARKERS, lambda settings: ConflictMarkers(**settings)),
    IntegrationProvider(TRAILING_WHITESPACE, lambda settings: TrailingWhitespace(**settings)),
)
_providers: dict[str, IntegrationProvider] = {item.manifest.key: item for item in _BUILT_IN}


def install_integrations(providers: Iterable[IntegrationProvider]) -> None:
    global _providers
    offered = (*_BUILT_IN, *providers)
    IntegrationCatalog(item.manifest for item in offered)  # refuses a repeated key
    _providers = {item.manifest.key: item for item in offered}


def catalog() -> IntegrationCatalog:
    return IntegrationCatalog(item.manifest for item in _providers.values())


def _provider(key: str) -> IntegrationProvider:
    if (provider := _providers.get(key)) is None:
        raise ValueError("This integration is not installed on this host.")
    return provider


def _unavailable(key: str, error: Exception) -> CatalogError:
    logger.warning("Integration %s is unavailable: %s", key, type(error).__name__)
    return integration_unavailable()


def validate_settings(key: str, settings: dict[str, Any]) -> dict[str, Any]:
    provider = _provider(key)
    values = provider.manifest.configure(settings)
    if provider.check_settings is not None:
        try:
            provider.check_settings(dict(values))
        except ValueError:
            # Not the provider's own text: a failed conversion, for example, repeats the value.
            raise ValueError("The integration refuses these settings.") from None
        except Exception as error:
            raise _unavailable(key, error) from None
    return values


def review_check(key: str, settings: dict[str, Any]) -> ReviewCheck:
    provider, values = _provider(key), validate_settings(key, settings)
    if provider.review_check is None:
        raise ValueError("This integration has no review check.")
    try:
        check = provider.review_check(values)
        if check.key != key:
            raise ValueError("The review check does not carry the key of its integration.")
    except Exception as error:
        raise _unavailable(key, error) from None
    return check


def health(key: str, settings: dict[str, Any]) -> str:
    try:
        provider, values = _provider(key), validate_settings(key, settings)
        if provider.review_check is not None:
            review_check(key, settings)
        ready = provider.is_ready is None or provider.is_ready(values) is True
    except Exception as error:  # host code may fail in any way
        logger.warning("Health check of integration %s failed: %s", key, type(error).__name__)
        return HEALTH_UNAVAILABLE
    return HEALTH_READY if ready else HEALTH_UNAVAILABLE


__all__ = ["HEALTH_READY", "HEALTH_UNAVAILABLE", "REVIEW_CHECK", "REVIEW_DIFF_READ", "IntegrationProvider", "catalog",
           "health", "install_integrations", "review_check", "validate_settings"]
