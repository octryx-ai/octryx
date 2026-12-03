"""The built-in detectors: RE2 finds candidates in linear time, validators decide."""

from __future__ import annotations

from collections.abc import Callable

import re2

from ..model_gateway.inbound.secret_scan import secret_spans
from .findings import Finding
from .validators import IBAN_LENGTHS, iban_valid
from .vocabulary import (
    CATEGORY_PII,
    CATEGORY_SECRETS,
    CONFIDENCE_HIGH,
    CONFIDENCE_MEDIUM,
    DETECTOR_EMAIL,
    DETECTOR_IBAN,
    DETECTOR_PHONE,
    DETECTOR_SECRETS,
)

MAX_CANDIDATES = 5000


def _options() -> re2.Options:
    options = re2.Options()
    options.log_errors = False
    return options


_OPTIONS = _options()


def _compile(pattern: str):
    return re2.compile(pattern, _OPTIONS)


_IBAN = _compile(r"[A-Z]{2}[0-9]{2}(?: ?[A-Z0-9]){10,40}")
_EMAIL = _compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*"
    r"\.[A-Za-z]{2,24}"
)
_E164 = _compile(r"\+[1-9](?:[ -]?[0-9]){7,14}")
# National numbers by shape alone: a trunk 0, an area of up to four digits, then grouped digits (Swiss 0xx xxx xx xx,
# German 0xxx xxxxxxx, British 0xxxx xxxxxx); dates and versions fall below the digit floor.
_NATIONAL = _compile(r"\(?0[0-9]{1,4}\)?(?:[ /.-][0-9]{2,6}){1,4}")
_NATIONAL_DIGITS = (9, 12)
_NANP = _compile(r"\(?[2-9][0-9]{2}\)?[ .-][2-9][0-9]{2}[ .-][0-9]{4}")
_PHONE_KEYWORD = _compile(r"(?i)\b(?:tel|phone|mobile|fax)\b\.?[ \t]*[:=#]?[ \t]*(\(?[0-9][0-9 ()/.-]{5,20}[0-9])")


class CandidateLimitError(Exception):
    pass


def _wordish(char: str) -> bool:
    return char.isalnum() or char == "_"


def _bounded(text: str, start: int, end: int) -> bool:
    return (start == 0 or not _wordish(text[start - 1])) and (end >= len(text) or not _wordish(text[end]))


def _matches(pattern, text: str):
    for count, match in enumerate(pattern.finditer(text)):
        if count >= MAX_CANDIDATES:
            raise CandidateLimitError()
        yield match


def _continues_digits(text: str, start: int) -> bool:
    # A grouped IBAN or account number ("DE89 3704 0044 ...") continues a token with digits; a phone follows a word
    # or ends a list item ("044 555 12 34, 0176 ...").
    index = start - 1
    while index >= 0 and text[index] in " \t":
        index -= 1
    if index < 0 or text[index] in ",;:)":
        return False
    token_end = index + 1
    while index >= 0 and not text[index].isspace():
        index -= 1
    return any(char.isdigit() for char in text[index + 1:token_end])


def _digits(value: str) -> str:
    return "".join(char for char in value if char.isdigit())


def _iban_end(text: str, start: int, length: int) -> int | None:
    collected, index = 0, start
    while index < len(text) and collected < length:
        char = text[index]
        if char.isascii() and char.isalnum():
            collected += 1
        elif not (char == " " and collected and index + 1 < len(text) and text[index + 1] != " "):
            return None
        index += 1
    return index if collected == length else None


def find_iban(text: str) -> list[Finding]:
    found: list[Finding] = []
    for match in _matches(_IBAN, text):
        start = match.start()
        length = IBAN_LENGTHS.get(text[start:start + 2])
        if length is None or (start > 0 and _wordish(text[start - 1])):
            continue
        end = _iban_end(text, start, length)
        if end is None or (end < len(text) and _wordish(text[end])):
            continue
        if iban_valid(text[start:end].replace(" ", "")):
            found.append(Finding(DETECTOR_IBAN, CATEGORY_PII, CONFIDENCE_HIGH, start, end))
    return found


def find_email(text: str) -> list[Finding]:
    return [Finding(DETECTOR_EMAIL, CATEGORY_PII, CONFIDENCE_MEDIUM, match.start(), match.end())
            for match in _matches(_EMAIL, text) if match.end() >= len(text) or not _wordish(text[match.end()])]


def find_phone(text: str) -> list[Finding]:
    found: list[Finding] = []
    for match in _matches(_E164, text):
        if _bounded(text, match.start() + 1, match.end()) and (match.start() == 0 or not _wordish(
                text[match.start() - 1])):
            found.append(Finding(DETECTOR_PHONE, CATEGORY_PII, CONFIDENCE_MEDIUM, match.start(), match.end()))
    for pattern in (_NATIONAL, _NANP):
        for match in _matches(pattern, text):
            start, end = match.start(), match.end()
            digits = len(_digits(text[start:end]))
            shaped = pattern is _NANP or _NATIONAL_DIGITS[0] <= digits <= _NATIONAL_DIGITS[1]
            if shaped and _bounded(text, start, end) and (start == 0 or text[start - 1] not in "+.,/-") and not (
                    _continues_digits(text, start) or any(item.start < end and start < item.end for item in found)):
                found.append(Finding(DETECTOR_PHONE, CATEGORY_PII, CONFIDENCE_MEDIUM, start, end))
    for match in _matches(_PHONE_KEYWORD, text):
        start, end = match.start(1), match.end(1)
        if 7 <= len(_digits(text[start:end])) <= 15 and (end >= len(text) or not text[end].isdigit()) and not any(
                item.start <= start < item.end for item in found):
            found.append(Finding(DETECTOR_PHONE, CATEGORY_PII, CONFIDENCE_MEDIUM, start, end))
    return found


def find_secrets(text: str) -> list[Finding]:
    return [Finding(DETECTOR_SECRETS, CATEGORY_SECRETS, CONFIDENCE_HIGH, start, end, kind)
            for kind, start, end in secret_spans(text)]


# Detectors that do not depend on another detector's findings, in the order they run.
INDEPENDENT: dict[str, Callable[[str], list[Finding]]] = {
    DETECTOR_IBAN: find_iban,
    DETECTOR_EMAIL: find_email,
    DETECTOR_PHONE: find_phone,
    DETECTOR_SECRETS: find_secrets,
}


def find_builtin(text: str, enabled: frozenset[str]) -> list[Finding]:
    found: list[Finding] = []
    for detector_id, finder in INDEPENDENT.items():
        if detector_id in enabled:
            found.extend(finder(text))
    return found


__all__ = [
    "INDEPENDENT",
    "MAX_CANDIDATES",
    "CandidateLimitError",
    "find_builtin",
    "find_email",
    "find_iban",
    "find_phone",
    "find_secrets",
]
