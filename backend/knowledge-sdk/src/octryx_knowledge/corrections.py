"""Deterministic regression checks for a human-confirmed, cited replacement.

The host must reauthorize the source and check its revision before every run.
A match means the literal correction recurs, not that arbitrary prose is true.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Literal

__all__ = ["Verdict", "check_answer"]

Verdict = Literal["matched", "contradicted", "inconclusive"]
_KEY = re.compile(r"(?<!\w)[a-f0-9]{32}:[1-9][0-9]{0,9}(?!\w)")
_MAX_ANSWER = 100_000


def _literal(value: str) -> str:
    # Retain case, punctuation inside a statement, signs and decimal separators.
    text = " ".join(unicodedata.normalize("NFC", value).split())
    return text.removesuffix(".").rstrip()


_LINK = re.compile(r"\[[^\]\n]{1,512}\]\((?:https?://|/)[^()\s]{1,4096}\)")


def _claim(line: str) -> str:
    # The host resolves links against live permissions. A URL alone never proves a match.
    line = _KEY.sub("", _LINK.sub("", line))
    for _ in range(2):
        line = re.sub(r"\[\s*\]|\(\s*\)|``", "", line)
    return _literal(line.strip().removeprefix("- ").removeprefix("* "))


def check_answer(*, quote: str, correction: str, answer: str, evidence_key: str) -> Verdict:
    """Compare complete statements only. Paraphrases and missing citations require review."""
    if not _KEY.fullmatch(evidence_key) or not 0 < len(answer) <= _MAX_ANSWER:
        return "inconclusive"
    original, expected = _claim(quote), _claim(correction)
    if not original or not expected or original == expected:
        return "inconclusive"
    supported = False
    fenced = False
    for raw in answer.splitlines():
        line = raw.strip()
        if line.startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced or line.startswith(">"):
            continue
        # Check the key on the same statement. Keep a reference following a period attached.
        line = re.sub(r"\.\s+(?=[\[`(]{0,2}[a-f0-9]{32}:\d)", " ", line)
        for part in re.split(r"(?<=[.!?])\s+", line):
            keys = _KEY.findall(_LINK.sub("", part))
            claim = _claim(part)
            if claim == original:
                return "contradicted"
            if claim == expected and evidence_key in keys:
                supported = True
    return "matched" if supported else "inconclusive"
