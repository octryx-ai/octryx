"""Advisory check for a requested subject that the answer clearly leaves out.
Anything ambiguous, such as a pronoun or an unrelated statement that may be a paraphrase, counts as an answer."""

from __future__ import annotations

import re
import unicodedata

from .answer_quality_patterns import _GAP
from .answer_quality_text import _digest, _sentences, prose
from .answer_quality_vocabulary import _stem, _translated

_MAX_CHARS, _MAX_PARTS, _MAX_ANCHORS = 50_000, 8, 64
_DETERMINERS = frozenset(
    "the a an our your der die das den dem des ein eine einen einem einer eines unser unsere unseren".split())
_PREPOSITIONS = frozenset(
    "for of in on at by from to with about after before für von in im am an auf bei mit nach vor zu zum zur".split())
_STOP = _DETERMINERS | _PREPOSITIONS | frozenset((
    "what when where which who whom whose why how is are was were be been being do does did done has have had can "
    "could will would should may might must shall and or but if then than as into over under during since until not "
    "no yes only there here it its this that these those they them their he she we you i me my us because due so "
    "please happen happens happened exactly actually long much many more most some any very just now still already "
    "wer wen wem wessen wann wo wohin woher warum wieso weshalb wodurch womit wofür wie welche welcher welches "
    "welchen welchem ist sind war waren wird werden wurde wurden worden sein hat haben hatte hatten kann können "
    "konnte soll sollen sollte muss müssen darf und oder aber wenn falls dann als aus über unter durch während seit "
    "bis gegen ohne um nicht kein keine keinen nein ja nur es er sie ihn ihm ihr ihre ihren wir du ich mir uns man "
    "dies diese dieser dieses diesen diesem weil da so bitte gibt passiert passierte geschieht geschah genau "
    "eigentlich lange viel viele mehr sehr noch schon bereits jetzt nun laut sich"
).split())
_CONJUNCTIONS = {"and", "und", "sowie"}

_QUESTION_WORD = (r"(?:what|when|where|which|who|why|how|was|wann|wo|wer|warum|wieso|weshalb|wodurch|wofür|wie|"
                  r"welche[rsnm]?)\b")
_OPENER = re.compile(
    rf"\W*(?:{_QUESTION_WORD}|(?:is|are|were|do|does|did|has|have|can|could|will|would|should|ist|sind|waren|wird|"
    r"werden|wurden?|hat|haben|kann|können|soll|sollte)\b)", re.I)
_JOINED = re.compile(
    rf",?\s+(?:and|und|sowie)\s+(?={_QUESTION_WORD})|,\s+(?=(?:why|how|warum|wieso|weshalb)\b)", re.I)
_QUOTED = re.compile(
    r"```.*?(?:```|\Z)|^[ \t]*>[^\n]*|https?://\S+|\bknowledge_\w+|`[^`\n]*\?[^`\n]*`"
    r"|\"[^\"\n]*\"|“[^”\n]*”|„[^“”\n]*[“”]|«[^»\n]*»|»[^«\n]*«|‚[^‘’\n]*[‘’]", re.S | re.M)
_REPORTED = re.compile(
    r"\b(?:asks?|asked|fragt\w*|gefragt|example|beispiel|titled?|titel)\b[^?\n]{0,80}:", re.I)
_REQUEST = re.compile(
    r"\W*(?:please|bitte|(?:can|could|would|will) you|(?:kannst|könntest|würdest) du|(?:können|könnten|würden) sie)\b",
    re.I)
# These questions depend on something said before, so an answer need not name their subject.
_DEPENDENT = re.compile(
    r"^\W*(?:or|oder|if (?:so|not|yes|no)|(?:wenn|falls) (?:ja|nein|nicht|so))\b"
    r"|\b(?:it|its|they|them|their|er|sie|(?<!gibt )es|ihn|ihm|ihre?[nmrs]?|davon|dafür|dagegen|daran|darauf|dazu|"
    r"damit|dessen|deren)\b", re.I)
_RELATION = re.compile(
    r"\b(?:between|versus|vs|difference|compare\w*|combination|interact\w*|together|zwischen|unterschied\w*|"
    r"vergleich\w*|zusammen\w*|kombination)\b", re.I)

_COMBINED = re.compile(
    r"\b(?:both|each|all|same|likewise|similarly|also|too|either|neither|respectively|others?|latter|former|together|"
    r"they|them|beid\w*|jeweils|jede[rsnm]?|alle[nrs]?|gleiche[nrsm]?|(?:der|die|das|den|dem)selben?|ebenso|"
    r"ebenfalls|auch|weder|andere[nrsm]?|letztere\w*|erstere\w*|zusammen|gemeinsam\w*)\b", re.I)
_REFERENCE = re.compile(
    r"\W*(?:it|this|that|these|those|he|she|er|sie|es|dies\w*|dadurch|damit|dafür|so|"
    r"das (?:ist|war|wird|wurde|soll\w*|hat|kann|dient\w*|liegt|lag|geschah|geschieht))\b", re.I)
_VERDICT = re.compile(r"\W*(?:yes|no|ja|nein)\b", re.I)
_LINK = re.compile(
    r",?\s+(?:and|but|while|whereas|therefore|hence|so(?: that)?|in order to|und|aber|während|sodass|damit|deshalb|"
    r"daher)\s+|,\s+um\s+|,?\s+to\s+(?=(?:avoid|prevent|ensure|rule|catch|detect|confirm|verify|protect)\b)", re.I)
_LIST_MARK = re.compile(r"^[ \t]*(?:[-*+•]|\d{1,2}[.)])[ \t]+", re.M)
_SOURCE_LINE = re.compile(r"\W*(?:sources?|evidence|references?|quellen?|belege?|nachweise?)\W*:", re.I)

_TOKEN = re.compile(r"`[^`\n]+`|[^\W_][\w-]*|,")
_NAME = re.compile(r"[A-ZÄÖÜ`_]|[a-z]\d")

_ORDINALS = frozenset(map(_stem, (
    "first second third fourth last next additional extra erste zweite dritte vierte letzte nächste zusätzliche"
).split()))
# Answers routinely express these without the word itself, so they never identify a subject on their own.
_ABSTRACT = frozenset(map(_stem, (
    "reason cause trigger triggered rationale purpose motive motivation background explanation effect impact result "
    "consequence outcome benefit advantage disadvantage risk problem issue solution status state meaning detail "
    "difference value number amount time date duration name owner recommendation step answer question source evidence "
    "new old current exact main actual specific possible "
    "grund gründe anlass ursache auslöser begründung zweck sinn motiv hintergrund erklärung auswirkung wirkung folge "
    "ergebnis konsequenz vorteil nachteil risiko problem lösung stand zustand bedeutung unterschied wert anzahl "
    "menge zeitpunkt zeit datum dauer verantwortlicher empfehlung schritt antwort frage quelle beleg nachweis "
    "neue alte aktuelle genaue eigentliche konkrete mögliche"
).split()))


def _topics(text: str) -> set[str]:
    return {_stem(word) for word in re.findall(r"[^\W_]+", text)
            if len(word) > 1 and not word.isdigit() and word.casefold() not in _STOP}


def _mark(stem: str, salt: str) -> str:
    # The salt is not secret: marks prevent casual disclosure and linking between turns, not guessing of words.
    return _digest(f"{salt}part:{stem}")[:16]


def _marks(stems: set[str], salt: str) -> set[str]:
    return {_mark(stem, salt) for stem in stems}


def _with_pieces(stems: set[str]) -> set[str]:
    # The ends of a long compound recognise its components in the answer.
    return stems | {piece for stem in stems if len(stem) >= 9 for piece in (stem[:5], stem[-5:])}


def _all_pieces(stems: set[str]) -> set[str]:
    return stems | {piece for stem in stems for n in range(4, min(48, len(stem))) for piece in (stem[:n], stem[-n:])}


def _is_stop(token: str) -> bool:
    return token == "," or token.casefold() in _STOP


def _named_subjects(tokens: list[str]) -> set[str]:
    # A noun phrase after a determiner, a capitalised noun or name, or an identifier.
    found, led = set(), 0
    for position, token in enumerate(tokens):
        if token.casefold() in _DETERMINERS:
            led = 3
        elif _is_stop(token):
            led = 0
        else:
            if led or (position and _NAME.search(token)):
                found |= _topics(token)
            led = max(led - 1, 0)
    return found - _ABSTRACT


def _subject_before(tokens: list[str], end: int) -> tuple[set[str], int]:
    head = end - 1
    if head < 1 or _is_stop(tokens[head]):
        return set(), end
    if _NAME.search(tokens[head]):
        start = head - 1 if tokens[head - 1].casefold() in _DETERMINERS else head
        return _topics(tokens[head]), start
    for start in range(head - 1, max(head - 4, -1), -1):
        if tokens[start].casefold() in _DETERMINERS:
            return _topics(" ".join(tokens[start + 1:end])), start
        if _is_stop(tokens[start]):
            break
    return set(), end


def _subject_after(tokens: list[str], start: int) -> set[str]:
    led = False
    while start < len(tokens) and tokens[start].casefold() in _DETERMINERS | _PREPOSITIONS:
        led |= tokens[start].casefold() in _DETERMINERS
        start += 1
    phrase = []
    for token in tokens[start:start + 3]:
        if _is_stop(token):
            break
        phrase.append(token)
        if _NAME.search(token):
            return _topics(" ".join(phrase)) if led or len(phrase) == 1 else set()
    if not led or not phrase:
        return set()
    # Without capitalisation a following word may be the verb, unless the first one only qualifies a noun.
    return _topics(" ".join(phrase[:2 if _topics(phrase[0]) <= _ORDINALS | _ABSTRACT else 1]))


def _shared_subjects(question: str, tokens: list[str]) -> list[set[str]]:
    if _RELATION.search(question):
        return []
    for position, token in enumerate(tokens):
        if token.casefold() not in _CONJUNCTIONS:
            continue
        left, start = _subject_before(tokens, position)
        groups = [left, _subject_after(tokens, position + 1)]
        if not all(group - _ABSTRACT for group in groups):
            continue
        while start > 1 and tokens[start - 1] == ",":
            earlier, start = _subject_before(tokens, start - 1)
            if not earlier - _ABSTRACT:
                break
            groups.insert(0, earlier)
        return groups
    return []


def _questions(prompt: str) -> list[tuple[str, bool]]:
    found = []
    for sentence in _sentences(_QUOTED.sub(" ", prompt)):
        text = _LIST_MARK.sub("", sentence).rstrip(" \t\r*_)")
        if not text.endswith("?") or _REPORTED.search(text) or _REQUEST.match(text):
            continue
        pieces = [piece for piece in _JOINED.split(text) if piece.strip()]
        found.extend((piece, not _DEPENDENT.search(piece) and (len(pieces) == 1 or bool(_OPENER.match(piece))))
                     for piece in pieces)
    return found


# In coordinated modifiers the shared noun alone cannot account for either requested distinction.
_PAIR = re.compile(
    r"\b([\w]{3,40})-\s+und\s+([^\W\d_]{3,40})(?:-[^\W\d_]+)?\b"
    r"|\b([a-z]{3,40})\s+and\s+([a-z]{3,40})\s+(?:checks|tests|limits|requirements|controls|rules)\b", re.I)


def request_parts(prompt: str, salt: str) -> list[dict]:
    # Salted marks per requested subject, or nothing if no omission could be recognised.
    if not salt or len(prompt) > _MAX_CHARS:
        return []
    parts: list[tuple[set[str], set[str]]] = []
    modifiers = set()
    for question, independent in _questions(unicodedata.normalize("NFC", prompt)):
        tokens = _TOKEN.findall(question)
        pair = _PAIR.search(question)
        if pair and not _RELATION.search(question) and (independent or _OPENER.match(question)):
            groups = [_topics(word) for word in pair.groups() if word]
            if all(groups):
                # A shared suffix cannot identify which modifier was addressed.
                groups = [group | {s[:5] for s in group if len(s) >= 9} for group in groups]
                parts.extend((group, group) for group in groups)
                modifiers.update(set().union(*groups))
                continue
        if independent and (groups := _shared_subjects(question, tokens)):
            parts.extend((_with_pieces(group), group - _ABSTRACT) for group in groups)
        elif topics := _topics(question):
            parts.append((_with_pieces(topics), _named_subjects(tokens) if independent else set()))
    if not 2 <= len(parts) <= _MAX_PARTS:
        return []
    result = []
    for index, (stems, subjects) in enumerate(parts):
        # A word used in several questions cannot show which of them was answered.
        elsewhere = set().union(*(other for i, (other, _) in enumerate(parts) if i != index))
        distinct = stems - elsewhere
        if len(distinct) > _MAX_ANCHORS:
            return []
        if distinct:
            result.append({"anchors": sorted(_marks(distinct, salt)), "named": bool(subjects - elsewhere)})
            if distinct & modifiers:
                result[-1]["modifier"] = True
    return result if len(result) > 1 and any(part["named"] for part in result) else []


def _may_answer_otherwise(text: str, covered: set[str], salt: str) -> bool:
    # A statement tied to no answered subject may answer the remaining question in other words.
    sentences = []
    for sentence in _sentences(text):
        line = sentence.strip()
        if line and not line.startswith("#") and not line.rstrip("*_ ").endswith((":", "?")) \
                and not _SOURCE_LINE.match(line):
            fragments = [(part, _topics(part)) for part in _LINK.split(line)]
            sentences.append([(part, topics, bool(_marks(topics | _translated(topics), salt) & covered))
                              for part, topics in fragments])
    known = set().union(*(topics for parts in sentences for _, topics, anchored in parts if anchored))
    for parts in sentences:
        # Next to an answered subject, a single word is usually part of an enumeration.
        needed = 2 if any(anchored for _, _, anchored in parts) else 1
        for part, topics, anchored in parts:
            if anchored:
                continue
            if any(pattern.match(part) for pattern in (_REFERENCE, _VERDICT)) or _GAP.search(part):
                return True
            if (topics | _translated(topics)) & known:
                known |= topics
            elif len(topics) + bool(re.search(r"\d", part)) >= needed:
                return True
    return False


def missing_part(answer: str, flags: dict, salt: str) -> bool:
    # Whether one requested subject is answered while another is clearly absent.
    parts = flags.get("parts")
    if not parts or not salt or len(answer) > _MAX_CHARS:
        return False
    text = _LIST_MARK.sub("", unicodedata.normalize("NFC", prose(answer)))
    topics = _topics(text)
    translated = _marks(_translated(topics), salt)
    exact, loose = _marks(topics, salt) | translated, _marks(_all_pieces(topics), salt) | translated
    covered = {mark for part in parts if exact.intersection(part["anchors"]) for mark in part["anchors"]}
    if not covered:
        covered = {mark for p in parts if loose.intersection(p["anchors"]) for mark in p["anchors"]}
    missing = [p for p in parts if p["named"] and not loose.intersection(p["anchors"])]
    if not covered or not missing:
        return False
    if any(p.get("modifier") for p in missing):
        return not re.search(r"\b(?:both|beid\w*|respectively|jeweils)\b", text, re.I)
    return not _COMBINED.search(text) and not _may_answer_otherwise(text, covered, salt)
