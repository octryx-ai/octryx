"""A repository address of a sync request: one that names no supported repository is an invalid evidence request."""

from __future__ import annotations

from ....repository_hosts import (
    RepositoryAddressError,
    RepositoryLocation,
)
from ....repository_hosts import parse_datacenter_repository as _datacenter_repository
from ....repository_hosts import parse_repository_url as _repository_url
from ...ledger.errors import InvalidEvidenceRequestError


def parse_datacenter_repository(raw: object, base: str) -> RepositoryLocation:
    try:
        return _datacenter_repository(raw, base)
    except RepositoryAddressError:
        raise InvalidEvidenceRequestError() from None


def parse_repository_url(raw: object, *, known_host_only: bool) -> RepositoryLocation:
    try:
        return _repository_url(raw, known_host_only=known_host_only)
    except RepositoryAddressError:
        raise InvalidEvidenceRequestError() from None


__all__ = ["parse_datacenter_repository", "parse_repository_url"]
