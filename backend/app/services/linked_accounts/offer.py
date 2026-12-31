"""What an installed connector pack offers for linked accounts (its ``accounts`` module, ``PLATFORMS``)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any

ACCOUNT_ID = "account_id"
USERNAME = "username"


@dataclass(frozen=True, slots=True)
class IdForm:
    pattern: str
    text: str


@dataclass(frozen=True, slots=True)
class AccountLookup:
    # A governed read tool that confirms an account, and the answer's fields that name one.

    tool: str
    arguments: Callable[[str], dict[str, Any]]
    fields: tuple[str, ...]
    exact: bool = False

    def matches(self, identifier: str, user: dict[str, Any]) -> bool:
        if self.exact:
            return identifier in tuple(user.get(name) for name in self.fields)
        wanted = identifier.lower()
        return any(str(user.get(name) or "").lower() == wanted for name in self.fields)


@dataclass(frozen=True, slots=True)
class EmailLookup:
    # A governed read tool that finds an account by email, with the sentences of each refusal.

    tool: str
    account: str  # with its article, for "Only ... account is found by email."
    invalid: str
    unconfigured: str  # ``{errors}``: why each connection did not answer
    ambiguous: str
    missing: str


@dataclass(frozen=True, slots=True)
class WorkSource:
    # The tracker whose items name this account as their assignee.

    source_type: str
    connector: str
    proof_tool: str
    # Two platforms of one tracker are told apart by the items' host: on ``hosted_suffix`` or not.
    hosted_suffix: str = ""
    hosted: bool = False


@dataclass(frozen=True, slots=True)
class Platform:
    key: str
    label: str
    identifier: str  # ``account_id`` or ``username``
    description: str  # ``{products}``: the products of every installed pack that shares the platform
    order: int = 1000
    products: tuple[str, ...] = ()
    id_name: str = ""
    id_forms: tuple[IdForm, ...] = ()
    id_hint: str = ""
    lookups: tuple[AccountLookup, ...] = ()
    email: EmailLookup | None = None
    work: WorkSource | None = None
    scm_provider: str = ""
    scm_cloud: bool = False


def _shared(first: Platform, second: Platform) -> Platform:
    if (first.label, first.identifier, first.description) != (second.label, second.identifier, second.description):
        raise ValueError(f"Installed packs disagree on the account platform {first.key}")
    if (first.email and second.email) or (first.work and second.work) or (first.scm_provider and second.scm_provider):
        raise ValueError(f"Two installed packs own the same part of the account platform {first.key}")
    scm = first if first.scm_provider else second
    return replace(
        first,
        order=min(first.order, second.order),
        products=tuple(dict.fromkeys((*first.products, *second.products))),
        id_name=first.id_name or second.id_name,
        id_forms=tuple(dict.fromkeys((*first.id_forms, *second.id_forms))),
        id_hint=first.id_hint or second.id_hint,
        lookups=(*first.lookups, *second.lookups),
        email=first.email or second.email,
        work=first.work or second.work,
        scm_provider=scm.scm_provider,
        scm_cloud=scm.scm_cloud,
    )


def composed(offers: Iterable[Platform]) -> dict[str, Platform]:
    # The platforms of all packs; packs that share one each add their part, in the order given.
    found: dict[str, Platform] = {}
    for offer in offers:
        found[offer.key] = _shared(found[offer.key], offer) if offer.key in found else offer
    return {
        spec.key: replace(spec, description=spec.description.format(products=" and ".join(spec.products)))
        for spec in sorted(found.values(), key=lambda spec: spec.order)
    }


__all__ = ["ACCOUNT_ID", "USERNAME", "AccountLookup", "EmailLookup", "IdForm", "Platform", "WorkSource", "composed"]
