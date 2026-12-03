"""Synthetic values for the PII sample: made-up names, reserved example domains, test-range phone numbers."""

from __future__ import annotations

import random
from collections.abc import Callable

FIRST = {
    "de": ("Anna", "Lukas", "Mia", "Jonas", "Lea", "Felix", "Sophie", "Paul", "Laura", "Leon", "Marie", "Elias"),
    "en": ("Emily", "James", "Olivia", "Daniel", "Grace", "Henry", "Chloe", "Samuel", "Ruby", "Oliver", "Isla", "Noah"),
}
LAST = {
    "de": ("Keller", "Brunner", "Huber", "Wagner", "Schmid", "Vogel", "Graf", "Baumann", "Frei", "Meier", "Roth"),
    "en": ("Turner", "Hughes", "Carter", "Bennett", "Foster", "Hayes", "Morgan", "Price", "Ellis", "Reed", "Walsh"),
}
# Street number 0 and postal codes that cannot exist (CH 0000, DE/US 00000, UK districts numbered 0): no real address.
ADDRESSES = {
    "de": ("Lindenstrasse 0, 0000 Zürich", "Birkenweg 0, 0000 Bern", "Seestrasse 0, 0000 Thalwil",
           "Bahnhofplatz 0, 0000 Luzern", "Ahornallee 0, 00000 Berlin", "Rosengasse 0, 00000 München"),
    "en": ("0 Elm Road, Leeds LS0 0AB", "0 Maple Avenue, Springfield, IL 00000", "0 Harbour Lane, Bristol BS0 0TT",
           "0 Willow Close, Oxford OX0 0HG", "0 Cedar Street, Portland, OR 00000", "0 Mill Court, York YO0 0EP"),
}
# UK 07700 900xxx / 020 7946 0xxx and US 555-01xx are reserved for fiction; the Swiss and German numbers use area
# code 00 or 000, which neither country assigns, in the usual grouping.
PHONES = {
    "de": ("+41 00 555 12 34", "+49 00 5550 1234", "000 555 12 34", "0000 5550 1234", "+41 00 555 01 77",
           "000 555 98 76"),
    "en": ("+44 7700 900123", "07700 900456", "+1 202 555 0147", "(202) 555-0183", "+44 20 7946 0958",
           "202-555-0122"),
}
DOB = {
    "de": ("03.07.1979", "14. März 1987", "1985-11-02", "21.12.1990", "9. Mai 1968"),
    "en": ("14 March 1987", "03/07/1979", "1985-11-02", "July 3, 1979", "21 December 1990"),
}
EMAIL_DOMAINS = ("example.com", "example.org", "example.net")
_IBAN_FORMATS = (("DE", 8, 10), ("CH", 5, 12), ("AT", 5, 11))


def _iban_check(country: str, bban: str) -> str:
    digits = "".join(str(int(char, 36)) for char in bban + country + "00")
    return f"{98 - int(digits) % 97:02d}"


def _iban(rng: random.Random) -> str:
    country, bank, account = rng.choice(_IBAN_FORMATS)
    # Bank code 0 is assigned in none of these countries, so no generated IBAN names a real account.
    bban = "0" * bank + "".join(rng.choice("0123456789") for _ in range(account))
    compact = country + _iban_check(country, bban) + bban
    if rng.random() < 0.5:
        return compact
    return " ".join(compact[index:index + 4] for index in range(0, len(compact), 4))


def _person(rng: random.Random, lang: str) -> str:
    return f"{rng.choice(FIRST[lang])} {rng.choice(LAST[lang])}"


def _email(rng: random.Random, lang: str) -> str:
    local = f"{rng.choice(FIRST[lang])}.{rng.choice(LAST[lang])}".lower()
    return f"{local}@{rng.choice(EMAIL_DOMAINS)}"


def value_makers(lang: str) -> dict[str, Callable[[random.Random], str]]:
    return {
        "person": lambda rng: _person(rng, lang),
        "first": lambda rng: rng.choice(FIRST[lang]),
        "email": lambda rng: _email(rng, lang),
        "phone": lambda rng: rng.choice(PHONES[lang]),
        "iban": _iban,
        "address": lambda rng: rng.choice(ADDRESSES[lang]),
        "dob": lambda rng: rng.choice(DOB[lang]),
    }


# The labelled type of each slot: a first name alone is still a person.
SLOT_TYPES = {"person": "person", "first": "person", "email": "email", "phone": "phone", "iban": "iban",
              "address": "location", "dob": "date_of_birth"}
ENTITY_TYPES = ("person", "location", "phone", "email", "iban", "date_of_birth")

__all__ = ["ENTITY_TYPES", "SLOT_TYPES", "value_makers"]
