"""Mask questions and uncertainty without moving evidence offsets."""

from __future__ import annotations

import re

_SENTENCE = re.compile(r".+?(?:[.!?…]+[)\]\"'”»]*(?=\s|$)|$)", re.S)
_BRACKETED_QUESTION = re.compile(r"\([^()]*\?\s*\)|\[[^\[\]]*\?\s*\]")
_QUESTION = re.compile(r"\?[.!?…)\]\"'”»]*$")
_OPENER = (
    r"(?:do|does|did|is|are|was|were|has|have|had|can|could|should|would|will|shall|may|might|must|"
    r"who|what|when|where|why|which|how|whose|"
    r"ist|sind|war|waren|hat|haben|hatten?|wird|werden|wurden?|kann|können|soll|sollen|sollten?|muss|müssen|darf|"
    r"wer|was|wann|wo|warum|wieso|weshalb|wie|welche[rsnm]?)\b"
)
_OPENS_AS_QUESTION = re.compile(rf"\W*{_OPENER}", re.I)
_QUESTION_CLAUSE = re.compile(rf"[,–—]\s*(?:but|and|so|or|aber|und|oder|doch|also)\s+(?={_OPENER})", re.I)

_UNKNOWN = (
    r"(?:unknown|unclear|uncertain|unsure|unconfirmed|unresolved|undecided|undetermined|doubtful|open(?: question)?|"
    r"(?:not|n['’]t) (?:\w+ ){0,2}(?:known?|clear|certain|sure|confirmed|established|documented|recorded|"
    r"remember|recall)|"
    r"cannot (?:confirm|say|tell|verify)|no (?:\w+ )?(?:record|evidence|proof|confirmation|indication)|"
    r"unbekannt|unklar|ungewiss|unsicher|fraglich|offen|"
    r"nicht (?:\w+ ){0,2}(?:bekannt|klar|sicher|bestätigt|dokumentiert)|(?:weiß|weiss|wissen) nicht)"
)
_CLAUSE_END = r"[,;:]|\b(?:but|so(?! far)|therefore|aber|sondern|daher)\b"
_REST_OF_CLAUSE = rf"(?:(?!{_CLAUSE_END}).)*"
_REST_OF_CONJUNCT = rf"(?:(?!{_CLAUSE_END}|\b(?:and|und)\b).)*"
_DOUBTS = tuple(re.compile(pattern, re.I | re.S) for pattern in (
    # "Whether we agreed is unknown". "Whether or not" concedes a condition instead of leaving it open.
    rf"^\W*(?:whether(?! or not)|ob|what)\b[^:]*?\b{_UNKNOWN}\b",
    rf"(?:\b|(?<=n)){_UNKNOWN},?\s+(?:whether|if|that|what|which|who|ob|dass|was|wer|welche[rsnm]?)\b{_REST_OF_CLAUSE}",
    rf"\b(?:whether|ob)\b{_REST_OF_CONJUNCT}",
    rf"\b(?:may|might|could|would) (?:not )?(?:have|be that)\b{_REST_OF_CONJUNCT}",
    # A bracket holding nothing but the doubt qualifies the clause before it.
    rf"(?:^|(?<=[,;:])|(?<=\band\b)|(?<=\bund\b)){_REST_OF_CONJUNCT}\(\s*{_UNKNOWN}\s*\)",
    rf"\b(?:perhaps|maybe|possibly|probably|presumably|apparently|allegedly|supposedly|reportedly|"
    rf"vielleicht|möglicherweise|vermutlich|wahrscheinlich|angeblich|anscheinend)\b{_REST_OF_CONJUNCT}",
    rf"\b(?:(?:i|we) (?:think|believe|assume|suspect|guess)|(?:ich|wir) (?:glauben?|vermuten?))\b{_REST_OF_CONJUNCT}",
))


def _blank(match: re.Match[str]) -> str:
    return " " * len(match[0])


def _without_question(sentence: str) -> str:
    if not _QUESTION.search(sentence):
        return sentence
    clause = None if _OPENS_AS_QUESTION.match(sentence) else _QUESTION_CLAUSE.search(sentence)
    kept = sentence[:clause.start()] if clause else ""
    return kept.ljust(len(sentence))


def _asserted_sentence(match: re.Match[str]) -> str:
    sentence = _without_question(match[0])
    for doubt in _DOUBTS:
        sentence = doubt.sub(_blank, sentence)
    return sentence


def asserted_text(text: str) -> str:
    return _SENTENCE.sub(_asserted_sentence, _BRACKETED_QUESTION.sub(_blank, text))


__all__ = ["asserted_text"]
