"""A source that names a cause attributes it. Only a source that checked the cause verifies it."""

from __future__ import annotations

import re

from .answer_quality_patterns import (
    _ADVICE,
    _CAUSAL,
    _CAUSE,
    _HEDGED,
    _NEGATED,
    _PLANNED,
    _REASONED,
    _REPORTER,
    _SOURCE,
    _UNPROVEN,
)
from .answer_quality_text import _clauses, _conditional, _sentences

_ATTRIBUTES = re.compile(
    r"\battribut(?:es|ed|ing)\b(?: (?!are\b|were\b|is\b|was\b|from\b)[\w'’`-]+){0,12} to\b"
    r"|\b(?:ascribe[sd]?|blame[sd]?)\b|\b(?:zurückgeführt|zugeschrieben)\b"
    r"|\b(?:führt|führen|führte[n]?)\b[^.!?\n]{0,120}\bauf\b[^.!?\n]{0,120}\bzurück\b", re.I)
_CHECKED = re.compile(
    r"\b(?:verified|confirmed|confirms?|proven|proved|proves|validated|demonstrated|reproduced|bisected|"
    r"bestätigt\w*|verifiziert\w*|nachgewiesen\w*|bewiesen\w*|beweist|reproduziert)\b", re.I)
_CAUSE_WORD = re.compile(rf"\b{_CAUSE}\b", re.I)
_VERIFIED_CAUSE = re.compile(
    r"\b(?:verified|confirmed|proven|established|definitive|demonstrated)\s+(?:\w+\s+){0,2}cause\b"
    r"|\b(?:cause|causal (?:link|chain)|causality)\b[^.!?\n]{0,60}\b(?:verified|confirmed|proven|established)\b"
    r"|\b(?:confirm(?:s|ed)|prove[sdn]|verifie[sd]|demonstrate[sd])\b[^.!?\n]{0,80}\bcaused?\b"
    r"|\b(?:bestätigte|verifizierte|nachgewiesene|bewiesene|gesicherte|belegte)\w?\s+(?:\w+\s+)?ursache\b"
    r"|\b(?:ursache|kausalität|kausalzusammenhang|wirkkette)\b[^.!?\n]{0,60}"
    r"\b(?:bestätigt|verifiziert|nachgewiesen|bewiesen|gesichert|belegt)\b"
    r"|\b(?:bestätigt|beweist|belegt|verifiziert)\b[^.!?\n]{0,80}\b(?:ursache|verursacht\w*|ausgelöst)\b", re.I)
_NEITHER = re.compile(r"\b(?:neither|weder)\b", re.I)
_REQUIRED = re.compile(r"\b(?:must|needs?|muss|müssen)\b", re.I)
_RELATIVE_CAUSE = re.compile(
    r",\s*(?:die|der|das|was|welche[rs]?)\b[^,.!?;:\n]{0,120}\b(?:auslöste[n]?|verursachte[n]?|herbeiführte[n]?|"
    r"zu[rm]?\b[^,.!?;:\n]{1,60}\bführte[n]?|"
    r"(?:ausgelöst|verursacht|herbeigeführt) (?:hat|haben|hatte[n]?)\b(?!\s+(?:soll|dürfte|könnte|mag)))\b"
    r"|\b(?:that|which)\s+(?:(?:then|directly|ultimately|actually|eventually|subsequently|in turn|has|have|had)\s+)"
    r"{0,2}(?:caused|triggered|led to|resulted in|brought about)\b", re.I)
# Attribution at the start of a sentence covers all of it. Attribution of another word does not.
_FRAMED = re.compile(
    r"\W*(?:laut|gemäß|gemäss|nach angaben|according to|reportedly|as (?:stated|recorded|reported)|"
    r"(?:\w+\s+){1,3}zufolge)\b", re.I)
_TRAILING_SOURCE = re.compile(
    r"[^,(.!?;\n]{0,80}[,(]?\s*\b(?:so (?:das|der|die)|laut|gemäß|gemäss|nach angaben|according to|reportedly|"
    r"as (?:the|stated|recorded|reported))\b", re.I)
_SYMPTOMS_ONLY = re.compile(
    r"\b(?:ticket|report|comment|incident|issue|source|kommentar|bericht|vorfall|meldung|quelle|eintrag)\w*\b"
    r"[^.!?\n]{0,80}\b(?:"
    r"(?:only|merely|just|solely|nur|lediglich|ausschließlich|ausschliesslich) (?:\w+ ){0,3}(?:symptoms|symptomen?)"
    r"|(?:no|without|ohne|kein\w*) (?:\w+ ){0,2}(?:causes?|ursachen?)"
    r"|not (?:\w+ ){1,3}causes?|ursachen? nicht)\b", re.I)


def _attributed(sentence: str) -> bool:
    return any(p.search(sentence) for p in (_SOURCE, _REPORTER, _ATTRIBUTES))


def _states_cause(sentence: str) -> bool:
    cause = _CAUSAL.search(sentence)
    if not cause or sentence.rstrip().endswith("?") or _conditional(sentence):
        return False
    prefix = sentence[:cause.end()]
    return not (_NEGATED.search(prefix) or _HEDGED.search(prefix)
                or re.match(r"\s+(?:not|never|nicht|kein\w*)\b", sentence[cause.end():], re.I))


def _checks_cause(sentence: str) -> bool:
    return bool(_CHECKED.search(sentence) and not _NEGATED.search(sentence) and not _UNPROVEN.search(sentence)
                and any(p.search(sentence) for p in (_CAUSAL, _CAUSE_WORD, _REASONED, _ATTRIBUTES)))


def _claims_verified_cause(sentence: str) -> bool:
    if sentence.rstrip().endswith("?"):
        return False
    # A subordinate clause belongs to its verb. Other clauses may concern symptoms or another source.
    for clause in _clauses(re.sub(r",\s+(?=(?:dass|that)\b)", " ", sentence, flags=re.I)):
        claim = _VERIFIED_CAUSE.search(clause)
        if claim and not any(p.search(clause[:claim.end()]) for p in (
                _NEGATED, _NEITHER, _HEDGED, _PLANNED, _ADVICE, _REQUIRED)):
            return True
    return False


def _asserts_relative_cause(sentence: str) -> bool:
    # Whether a relative clause states a cause that the attribution in the sentence does not cover.
    if sentence.rstrip().endswith("?") or _conditional(sentence) or _FRAMED.match(sentence):
        return False
    for claim in _RELATIVE_CAUSE.finditer(sentence):
        prefix, suffix = sentence[:claim.end()], sentence[claim.end():]
        if not (_REPORTER.search(sentence[:claim.start()]) or _SOURCE.search(claim[0])
                or _TRAILING_SOURCE.match(suffix) or _NEGATED.search(prefix) or _HEDGED.search(prefix)
                or re.match(r"\s+(?:not|never|no|nicht|kein\w*)\b", suffix, re.I)):
            return True
    return False


def _reports_symptoms_only(sentence: str) -> bool:
    return not sentence.rstrip().endswith("?") and bool(_SYMPTOMS_ONLY.search(sentence))


def _cause_marks(sentences: list[str]) -> dict[str, bool]:
    stated = [s for s in sentences if _states_cause(s)]
    return {
        "cause_attributed": any(_ATTRIBUTES.search(s) for s in sentences) or any(map(_attributed, stated)),
        "symptoms_only": any(map(_reports_symptoms_only, sentences)),
        "cause_stated": any(not _attributed(s) for s in stated),
        "cause_checked": any(map(_checks_cause, sentences)),
    }


def _overstates_cause(answer: str, claims: list[dict], sources: list[dict]) -> bool:
    if any(s.get("cause_checked") or s.get("confirmed") for s in sources):
        return False
    attributed = any(s.get("cause_attributed") for s in claims)
    named = attributed or any(s.get("cause_stated") or s.get("unproven") for s in claims)
    sentences = _sentences(re.sub(r"[*`]+", "", answer))
    if any(s.get("symptoms_only") for s in claims) and not any(
        s.get("cause_stated") or s.get("cause_attributed") for s in claims
    ) and any(_states_cause(s) or _ATTRIBUTES.search(s) and not _NEGATED.search(s) for s in sentences):
        return True
    if named and any(map(_claims_verified_cause, sentences)):
        return True
    if _UNPROVEN.search(answer):
        return False
    # One source stating the cause does not settle it when the answer says another report only has symptoms.
    if any(map(_reports_symptoms_only, sentences)) and any(map(_asserts_relative_cause, sentences)):
        return True
    if not attributed or any(s.get("cause_stated") for s in sources):
        return False
    return any(_states_cause(s) and not _attributed(s) for s in sentences)
