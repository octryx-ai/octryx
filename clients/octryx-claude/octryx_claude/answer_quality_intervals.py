"""Compare earlier and current cadences in an answer with those that the cited passages state.
Only salted marks and fixed codes are stored. Unclear wording yields no fact, so it never raises a concern."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import NamedTuple

from .answer_quality_operations import _OPERATION, _operation
from .answer_quality_patterns import _CONDITION, _NEGATED
from .answer_quality_text import _KEY, _digest, _sentences, _uncertain

_MAX_ROWS, _MAX_SENTENCES, _MAX_SENTENCE = 128, 8192, 1000
_LABEL = re.compile(rf"^\[({_KEY.pattern})\]\r?$", re.M)


class _Cadence(NamedTuple):
    operation: str
    german: bool
    known: bool  # Every subject word can be compared across languages.
    subject: list[str]
    current: str
    previous: str  # Empty for a plain statement about the current cadence.
    number: str


_SCALES = (
    (r"ms|milliseconds?|millisekunden?", 0.001), (r"s|sek|secs?|sekunden?|seconds?", 1),
    (r"min|mins|minuten?|minutes?", 60), (r"h|std|stunden?|hours?", 3600),
    (r"tage?n?|days?", 86400), (r"wochen?|weeks?", 604800),
)
_UNITS = "|".join(pattern for pattern, _ in _SCALES)
_UNIT_WORD = re.compile(_UNITS, re.I)
_N = r"(?<![\w.,-])(\d{1,6}(?:[.,]\d{1,3})?)(?![.,]?\d)"
_U = rf"[\s-]?({_UNITS})(?!\w)"
_END = rf"(?:{_U}|(?=\s*(?:[.,;)]|$)))"
_OLD = r"(?:previously|formerly|earlier|originally|früher|zuvor|vorher|bisher|ursprünglich|ehemals)"
_NEW = r"(?:now|currently|jetzt|nun|nunmehr|inzwischen|mittlerweile|heute|aktuell|derzeit)"
_AND = r"(?:and|but|while|whereas|und|aber|während|wohingegen)"
_INSTEAD = r"(?:instead of|rather than|statt|anstatt|anstelle von)"
_WORDS = rf"(?:(?:,?\s|-)(?!{_AND}\b)[^\W\d_][\w'’]{{0,30}}){{0,4}}?"
_LEAD = rf"(?:\s(?!(?:{_NEW}|{_AND})\b)[^\W\d_][\w'’-]{{0,30}}){{0,4}}?\s"
_GAP_ANY = r"[^\d;]{0,80}?"
_GAP_CLAUSE = rf"(?:(?!\b{_AND}\b)[^\d;]){{1,80}}?"
# Name, pattern, and whether the first number is the current cadence.
_COMPARISONS = tuple((name, re.compile(pattern, re.I), first) for name, pattern, first in (
    ("change", rf"\b(?:from|von){_LEAD}{_N}(?:{_U}{_WORDS})?\s(?:to|auf){_LEAD}{_N}{_END}", False),
    ("change", rf"\b(?:to|auf){_LEAD}{_N}(?:{_U}{_WORDS})?\s(?:from|von){_LEAD}{_N}{_END}", True),
    ("instead", rf"{_N}(?:{_U}{_WORDS})?[\s,(–-]{{1,3}}(?:{_INSTEAD}|up from|down from|{_OLD})\b{_LEAD}{_N}{_END}",
     True),
    ("instead", rf"\b{_INSTEAD}{_LEAD}{_N}{_U}{_GAP_CLAUSE}{_N}{_U}", False),
    ("then", rf"\b{_OLD}\b{_GAP_ANY}{_N}{_U}{_GAP_ANY}\b{_NEW}\b{_GAP_ANY}{_N}{_U}", False),
    ("then", rf"\b{_NEW}\b{_GAP_ANY}{_N}{_U}{_GAP_ANY}\b{_OLD}\b{_GAP_ANY}{_N}{_U}", True),
))
_EVERY = r"(?:every|each|alle|jede\w?)"
_AFTER_EVERY = re.compile(rf"\b{_EVERY}\s$", re.I)
_ANY_EVERY = re.compile(rf"\b{_EVERY}\s\d", re.I)
_SINGLE = re.compile(rf"\b{_EVERY}\s{_N}{_U}", re.I)
_QUANTITY = re.compile(rf"{_N}{_U}", re.I)
_INTERVAL = re.compile(r"interval|cadence|frequen|takt\b|rhythmus", re.I)
# A comma before a subordinate clause keeps the words that qualify it.
_BOUNDARY = re.compile(rf",\s+(?!(?:dass|that|ob|whether)\b)|\s{_AND}\s|[()]", re.I)

_CHANGED = re.compile(
    r"\b(?:chang\w+|increas\w+|rais\w+|reduc\w+|lower\w+|extend\w+|shorten\w+|decreas\w+|switch\w+|moved|set|"
    r"geändert|erhöht|verlängert|verkürzt|reduziert|gesenkt|umgestellt|angehoben|gesetzt)\b", re.I)
_HISTORY = re.compile(
    rf"\b(?:old(?:er)? version|alt(?:e|en|er|es) version|{_OLD}|damals|einst|zunächst|anfangs|"
    r"initially|at (?:the|that) time|back then|used to|until|bis|before|"
    r"prior|vor de[mr]|histori\w+|temporar\w+|vorübergehend\w*)\b", re.I)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
_SINCE = re.compile(rf"\b(?:since|as of|seit|ab|{_NEW})\b", re.I)
_PAST = re.compile(r"\b(?:was|were|had|wurden?|war(?:en)?|hatten?)\b", re.I)
_OPEN = re.compile(
    r"\b(?:will|would|should|can|could|plan(?:s|ned)?|propos\w+|perhaps|maybe|seems?|appears?|wrong\w*|incorrect\w*|"
    r"false\w*|geplant\w*|soll\w*|künftig\w*|zukünftig\w*|kann|könn\w*|vorgeschlagen|vorgesehen|vielleicht|eventuell|"
    r"scheint|falsch\w*|fälschlich\w*|widerlegt)\b", re.I)

_GERMAN = re.compile(
    r"\b(?:alle|statt|wird|werden|wurden?|die|der|das|und|ist|jede\w?|lädt|von|auf|sekunden?|minuten|stunden?|"
    r"tage?n?|wochen?)\b", re.I)
_SOURCE_NAME = re.compile(r"\b(?:laut|gemäß|gemäss|according to)\s(?:(?:the|dem|der|den)\s)?[\w-]+", re.I)
_STOP = set(
    "the a an is are was were be been being has have had it its this that these they we to from of in on at by for "
    "with as every each instead rather than up down only also still again once whole full entire new since "
    "interval intervals cadence frequency "
    "der die das den dem des ein eine einen einem einer es er sie wir diese dieser dieses dass alle jede jeder jedes "
    "seit ab statt anstatt anstelle im in am bei beim von vom auf mit nach für zu so somit damit daher dabei hier "
    "intervall intervalle takt rhythmus frequenz".split())


def _stem(word: str, german: bool) -> str:
    word = word.casefold()
    if german:
        return re.sub(r"(?:en|es|e|n|s)$", "", word) if len(word) > 4 else word
    return re.sub(r"ies$", "y", word) if word.endswith("ies") else re.sub(r"(?<=\w{3})(?<!s)s$", "", word)


# General nouns only. Any other subject stays incomparable across languages.
_TERMS = {_stem(word, True): _stem(english, False) for english, words in {
    "file": "datei dateien", "page": "seite seiten", "list": "liste listen", "data": "daten",
    "image": "bild bilder", "table": "tabelle tabellen", "report": "bericht berichte",
    "document": "dokument dokumente", "configuration": "konfiguration konfigurationen",
    "setting": "einstellung einstellungen", "entry": "eintrag einträge", "value": "wert werte",
    "directory": "verzeichnis verzeichnisse", "folder": "ordner", "message": "nachricht nachrichten",
    "key": "schlüssel", "content": "inhalt inhalte", "template": "vorlage vorlagen", "index": "index",
    "status": "status", "cache": "cache",
}.items() for word in words.split()}
_KNOWN = set(_TERMS.values())


def _hash(salt: str, kind: str, value: str) -> str:
    return _digest(f"{salt}cadence-{kind}:{value}")[:16]


def _seconds(number: str, unit: str) -> float:
    scale = next(scale for pattern, scale in _SCALES if re.fullmatch(pattern, unit, re.I))
    return round(float(number.replace(",", ".")) * scale, 3)


def _subject(text: str, german: bool) -> set[str]:
    words = set()
    for word in re.findall(r"[^\W\d_][\w-]*", _SOURCE_NAME.sub(" ", text)):
        lower = word.casefold()
        # German nouns are capitalised. English adverbs end in -ly.
        if (lower in _STOP or (word[0].islower() if german else lower.endswith("ly"))
                or _UNIT_WORD.fullmatch(word) or _CHANGED.fullmatch(word)
                or re.fullmatch(rf"{_OLD}|{_NEW}|{_AND}", word, re.I)
                or any(pattern.search(word) for pattern in _OPERATION.values())):
            continue
        stem = _stem(word, german)
        words.add(_TERMS.get(stem, stem) if german else stem)
    return words


def _fact(text: str, current: float, previous: float | None, number: str, salt: str) -> _Cadence | None:
    operation = _operation(text)
    if not operation or _NEGATED.search(text) or _OPEN.search(text) or _uncertain(text):
        return None
    german = bool(_GERMAN.search(text))
    subject = _subject(text, german)
    return _Cadence(operation, german, subject <= _KNOWN, sorted(_hash(salt, "subject", word) for word in subject),
                    _hash(salt, "time", str(float(current))),
                    "" if previous is None else _hash(salt, "time", str(float(previous))),
                    _hash(salt, "number", str(float(number.replace(",", ".")))))


def _historical(text: str) -> bool:
    return bool(_HISTORY.search(text) or (_YEAR.search(text) and not _SINCE.search(text)))


def _compared(sentence: str, name: str, match: re.Match, first: bool, segment: tuple[int, int],
              salt: str) -> _Cadence | None:
    text = sentence[segment[0]:segment[1]]
    outside = f"{sentence[segment[0]:match.start()]} {sentence[match.end():segment[1]]}"
    every = any(_AFTER_EVERY.search(sentence[max(0, match.start(n) - 12):match.start(n)]) for n in (1, 3))
    if not every and (not _INTERVAL.search(text) or _ANY_EVERY.search(text)):
        return None  # How long something takes is not how often it happens.
    if name == "change" and not every and not _CHANGED.search(text):
        return None
    if name != "then" and _historical(outside):
        return None
    if name == "instead" and _PAST.search(outside) and not re.search(rf"\b{_NEW}\b", text, re.I) and (
            not _CHANGED.search(text)):
        return None
    left, left_unit, right, right_unit = match.groups()
    if not (left_unit or right_unit):
        return None
    # "2 instead of 20 seconds" gives one unit for both numbers.
    values = [(left, _seconds(left, left_unit or right_unit)), (right, _seconds(right, right_unit or left_unit))]
    (number, current), (_, previous) = values if first else values[::-1]
    return _fact(text, current, previous, number, salt) if current != previous else None


def _sentence_cadences(sentence: str, salt: str) -> Iterator[_Cadence]:
    bounds = [m.span() for m in _BOUNDARY.finditer(sentence)]
    taken: list[tuple[int, int]] = []
    for name, pattern, first in _COMPARISONS:
        for match in pattern.finditer(sentence):
            if any(match.start() < end and start < match.end() for start, end in taken):
                continue
            taken.append(match.span())
            segment = (max((end for _, end in bounds if end <= match.start()), default=0),
                       min((start for start, _ in bounds if start >= match.end()), default=len(sentence)))
            if fact := _compared(sentence, name, match, first, segment, salt):
                yield fact
    starts, ends = [0, *(end for _, end in bounds)], [*(start for start, _ in bounds), len(sentence)]
    for start, end in zip(starts, ends, strict=True):
        text = sentence[start:end]
        if any(start < right and left < end for left, right in taken) or len(_QUANTITY.findall(text)) != 1:
            continue
        match = _SINGLE.search(text)
        if match and not _historical(text) and not _PAST.search(text) and (
                fact := _fact(text, _seconds(*match.groups()), None, match[1], salt)):
            yield fact


def _cadences(text: str, salt: str) -> list[_Cadence]:
    text = re.sub(r"[*`]+", "", _KEY.sub("", re.sub(r"https?://\S+", "", text)))
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r"\b((?i:min|sek|sec|std))\.(?=\s[a-zäöü(])", r"\1", text)
    text = re.sub(r"\bonce (?:per|an?|every) (?=[a-z])", "every ", text, flags=re.I)
    text = re.sub(r"\beinmal (?:pro|je|in der) (?=[a-z])", "alle ", text, flags=re.I)
    # "Every second day" counts days, not seconds.
    text = re.sub(rf"\b({_EVERY}) (?=(?:second(?! (?:minute|hour|day|week))|"
                  r"minute|hour|day|week|sekunde|stunde|tag|woche)\b)", r"\1 1 ",
                  text, flags=re.I)
    sentences = [s for s in _sentences(text) if len(s) <= _MAX_SENTENCE and _QUANTITY.search(s)]
    if len(sentences) > _MAX_SENTENCES:
        return []
    found: list[_Cadence] = []
    for sentence in sentences:
        if sentence.rstrip().endswith("?") or _CONDITION.search(sentence):
            continue
        clauses = list(_sentence_cadences(sentence, salt))
        # "The file is checked ... and loaded ..." shares a subject within this sentence only.
        if len(clauses) == 2 and re.search(r"\b(?:and|und)\b", sentence, re.I):
            named = [row for row in clauses if row.subject]
            if len(named) == 1:
                owner = named[0]
                clauses = [row._replace(subject=owner.subject, known=owner.known, german=owner.german)
                           for row in clauses]
        found.extend(fact for fact in clauses if fact not in found)
        if len(found) > _MAX_ROWS:
            return []  # A partial list could miss the statement that supports the answer.
    return found


def _cadence_marks(text: str, salt: str) -> list[list]:
    # Cadences per passage: its key, or an empty key where the read carries no label, then the salted fact.
    labels = list(_LABEL.finditer(text))
    starts = [("", 0), *((m[1].lower(), m.end()) for m in labels)]
    ends = [*(m.start() for m in labels), len(text)]
    rows = []
    for (key, start), end in zip(starts, ends, strict=True):
        rows.extend([key, *fact] for fact in _cadences(text[start:end], salt))
        if len(rows) > _MAX_ROWS:
            return []
    return rows


def _related(claim: _Cadence, fact: _Cadence) -> bool | None:
    # None means that the subjects cannot be compared.
    left, right = set(claim.subject), set(fact.subject)
    if not left or not right:
        return None
    if left <= right or right <= left:
        return True
    return False if claim.german == fact.german or (claim.known and fact.known) else None


def _contradicts(claim: _Cadence, facts: list[_Cadence]) -> bool:
    related = [(fact, _related(claim, fact)) for fact in facts if fact.operation == claim.operation]
    near = [row for row in related if row[1]] or [row for row in related if row[1] is None]
    if any(fact.current == claim.current and (not claim.previous or fact.previous in ("", claim.previous))
           for fact, _ in near):
        return False
    compared = {(fact.current, fact.previous): (fact, same) for fact, same in near if fact.previous}
    if claim.previous and (claim.previous, claim.current) in compared:
        return True
    if not compared and not claim.previous:
        # Even without a history, copying the number with a different unit changes the interval.
        exact = [fact for fact, same in near if same and fact.subject == claim.subject]
        return len({fact.current for fact in exact}) == 1 and any(fact.number == claim.number for fact in exact)
    if len(compared) != 1:
        return False  # Several changes leave open which one the answer describes.
    fact, same = next(iter(compared.values()))
    if claim.previous:
        return bool(same or {claim.current, claim.previous} & {fact.current, fact.previous})
    return bool(same and (claim.current == fact.previous or claim.number == fact.number))


def _cadence_conflict(answer: str, cited: set[str], records: list[dict], salt: str) -> bool:
    # Whether the answer contradicts a change of cadence stated in a passage that was read and cited.
    facts = []
    for record in records:
        passages = record.get("passages") or []
        only = passages[0] if len(passages) == 1 else ""
        for key, *fact in (record.get("scope") or {}).get("cadences", []):
            key = key or only
            if key in passages and (not cited or key in cited):
                facts.append(_Cadence(*fact))
    return bool(facts) and any(
        _contradicts(claim, facts) for claim in _cadences(answer, salt))
