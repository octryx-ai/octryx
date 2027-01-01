"""Reading a few passages does not show that a measurement or ticket exists nowhere."""

from __future__ import annotations

import re
from collections.abc import Iterator

from .answer_quality_absence import _THAT
from .answer_quality_absence_claims import _CLAIMS, _HINT, _IS_NOUN, _JOIN, _KIND, _STEM, _compiled
from .answer_quality_patterns import _HEDGED
from .answer_quality_scope import _mark
from .answer_quality_status import _around, _claim_keys, _definitive, _plain
from .answer_quality_text import _cited, _sentences, prose

_MAX_MARKS = 64  # Absence statements kept per record

# A claim about named or inspected material is bounded. A conclusion drawn from that material is not.
_TURN = re.compile(
    r"\b(?:but|so(?!\sfar)|therefore|thus|hence|however|aber|daher|deshalb|somit|folglich|jedoch|doch)\b", re.I)
_PLACE = r"\b(?:in|within|among|across|im|innerhalb|unter)"
_FILL = r"(?!(?:no|there|is|are|exist\w*|kein\w*|gibt|gab|es|fehl\w*|lieg\w*|weder|wurden?)\b)[\w-]{1,40}"
_WHOLE = r"(?!(?:all\w{0,2}|any|every|entire|whole|gesamt\w*|ganz\w*|jede\w?|irgend\w*|sämtlich\w*)\b)"
_READ = (r"(?:read|reviewed|opened|cited|inspected|checked|examined|searched|retrieved|consulted|provided|gelesen|"
         r"geöffnet|geprüft|zitiert|durchsucht|untersucht|gesichtet|abgerufen|ausgewertet|vorliegend|eingesehen)"
         r"(?:e[nmrs]?)?\b")
_MATERIAL = (r"(?:passages?|sources?|documents?|excerpts?|sections?|pages?|reports?|tickets?|files?|results?|"
             r"material|passagen?|quellen?|dokument(?:en?|s)?|auszug|auszügen?|abschnitt(?:en?)?|seiten?|"
             r"bericht(?:en?|s)?|dateien?|treffern?|ergebnis(?:sen?)?|unterlagen|(?:text)?stellen?)\b"
             r"(?!\s(?:system|tool|tracker|database|store)s?\b)")
_BOUNDED = re.compile(
    rf"{_PLACE}(?:\s{_FILL}){{0,4}}?\s{_READ}(?:\s{_FILL}){{0,2}}?\s{_MATERIAL}"
    rf"|{_PLACE}(?:\s{_FILL}){{0,3}}?\s{_MATERIAL},?(?:\s{_FILL}){{0,4}}?\s{_READ}"
    rf"|{_PLACE}(?:\s{_WHOLE}{_FILL}){{0,3}}?\s{_MATERIAL}"
    rf"|\b(?:de[mnr])\s(?:[\w-]{{1,40}}\s){{0,2}}?{_MATERIAL}\sfehl"
    r"|\bin what (?:i|we|was)\b|\bas far as\b|\bto (?:my|our) knowledge\b|\bknown to (?:me|us)\b"
    r"|\bsoweit\b|\b(?:meines|unseres) wissens\b|\b(?:mir|uns)\b.{0,64}\b(?:bekannt|vorgelegt|zugänglich)\b", re.I)

_WRONG = (r"(?:wrong|incorrect|false|untrue|refuted|disproved|contradicted|falsch|widerlegt|unzutreffend|"
          r"stimmt nicht|trifft nicht zu|nicht (?:wahr|richtig|korrekt))\b")
_IS_WRONG = re.compile(rf"\b{_WRONG}", re.I)
_CALLED_WRONG = re.compile(
    rf"\W*(?:(?:this|that|das|dies)\s)?(?:(?:is|was|ist|war|wurde)\s(?:\w+\s)?)?{_WRONG}", re.I)
_CONTRADICTS = re.compile(
    r"\b(?:contrary to|wrongly|falsely|incorrectly|mistakenly|refut\w+|disprov\w+|entgegen|fälschlich\w*|"
    r"irrtümlich\w*|widerleg\w+)\b[^,;:]*(?:,\sdass\b[^,;:]*)?$", re.I)
_QUOTED = re.compile(
    r"\"[^\"\n]{1,400}\"|“[^”\n]{1,400}”|„[^“”\n]{1,400}[“”]|«[^»\n]{1,400}»|»[^«\n]{1,400}«"
    r"|‘[^’\n]{1,400}’|(?<!\w)'[^'\n]{1,400}'(?!\w)")

_LINKS = {"for", "of", "about", "on", "in", "regarding", "concerning", "covering", "behind",
          "für", "zu", "zur", "zum", "über", "von", "vom", "im", "bei", "beim", "bezüglich"}
_ARTICLES = {"the", "a", "an", "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer"}
_POINTING = re.compile(r"th(?:is|at|ese|ose|em)|it|its|dies(?:e[nmrs]?)?|ihn|ihm|ihr")
_ENDS = set(
    "and or nor but is are was were has have had been exist exists existed does do did no not neither there "
    "missing because since as while taken made created performed conducted und oder noch aber ist sind war waren "
    "wurde wurden gibt gab es existiert existieren existierte kein keine keinen keinem keiner nicht weder liegt "
    "liegen lag vor vorhanden fehlt fehlen weil während laut durchgeführt erstellt angelegt".split())
_GENERIC = _ENDS | _ARTICLES | _LINKS | set(
    "any other further additional separate dedicated formal single such new own corresponding matching related "
    "currently yet ever actually today weitere weiteren weiterer separate separates eigene eigenes eigenen "
    "entsprechende entsprechendes entsprechenden zugehörige zugehöriges bisher bislang derzeit aktuell".split())


def _parts(text: str) -> list[str]:
    # Quoted wording is reported, not claimed. A single code identifier can still name the subject.
    text = re.sub(r"```.*?(?:```|\Z)", " ", text, flags=re.S)
    text = re.sub(r"^[ \t]*>[^\n]*", "", text, flags=re.M)
    text = re.sub(r"`([^`\n]{1,400})`", lambda m: " " if " " in m[1].strip() else m[0], text)
    return [part for part in _sentences(_plain(_QUOTED.sub(" ", text))) if part.strip()]


def _tidy(part: str) -> str:
    # Removing a key must not separate the words around it.
    return re.sub(r"\s+", " ", re.sub(r"[(\[][\s,]*[)\]]", " ", prose(part))).strip()


def _disputed(before: str, after: str) -> bool:
    return bool(_CONTRADICTS.search(before) or _CALLED_WRONG.match(after)
                or (_THAT.search(before) and _IS_WRONG.search(after[:120])))


def _kinds(what: str) -> set[str]:
    nouns = [item.split()[-1] for item in re.split(_JOIN, what, flags=re.I) if item.strip()]
    return {kind for noun in nouns for kind, pattern in _KIND.items() if pattern.fullmatch(noun)}


def _topic(what: str, clause: str) -> set[str]:
    # The words that say what the missing artefact is about. An empty set means that no subject was named.
    words = {_STEM.sub("", word).strip("-") if _IS_NOUN.fullmatch(word) else word
             for word in re.findall(r"[\w-]+", what.casefold())}
    taking = after_noun = False
    for token in re.findall(r"[^\W_][\w-]*|[,;:]", clause.casefold()):
        noun = bool(_IS_NOUN.fullmatch(token))
        if taking and _POINTING.fullmatch(token):
            return set()  # "For this change" refers to a subject named elsewhere.
        if token in _LINKS or (after_noun and token in {"der", "des"}):
            taking = True
        elif noun or token in _ENDS or token in {",", ";", ":"}:
            taking = False
        elif taking and token not in _ARTICLES:
            words.add(token)
        after_noun = noun
    return {re.sub(r"(?:en|es|e|n|s)$", "", word) if len(word) > 4 else word
            for word in words if len(word) > 1 and word not in _GENERIC and not word.isdigit()}


_NEVER_MEASURED = (
    ("en", re.compile(r"(?<![\w-])([\w-]{1,128})\s+(?:was|were|has|have) never (?:been )?measured\b", re.I)),
    ("de", re.compile(r"(?<![\w-])([\w-]{1,128})\s+wurden? (?:nie|niemals) gemessen\b", re.I)),
)


# "Only A was measured" denies every other measurement.
# Function words are matched in lower case, so that "IT" and "A" remain usable identifiers.
_PREP = (r"in|on|at|of|by|for|during|under|with|before|after|since|until|from|per|within|im|am|an|auf|bei|beim|für|"
         r"während|unter|mit|vor|nach|seit|bis|ab|von|vom|zu|zur|zum|durch")
_STOP = (rf"{_PREP}|and|or|but|while|und|oder|aber|sowie|that|which|who|what|if|when|dass|ob|wenn|only|nur|not|never|"
         r"nicht|nie|was|were|is|are|has|have|been|be|will|wurden?|wird|werden|worden|ist|sind|hat|haben|soll\w*|kann|"
         r"können|muss|müssen|darf|measured|gemessen")
_TOKEN = (rf"(?!(?-i:{_STOP})(?![\w-]))\w(?:[\w+#/.-]{{0,38}}[\w+#])?(?![\w+#/-]|\.\w)")
_MEASURED_ITEM = rf"{_TOKEN}(?:\s{_TOKEN}){{0,3}}"
_TARGET = rf"(?P<what>{_MEASURED_ITEM}(?:(?:,?\s(?:and|und|sowie)\s|,\s){_MEASURED_ITEM}){{0,4}})"
_TARGET_END = rf"(?=\s*(?:[^\w\s]|$)|\s(?:{_PREP}|and|but|while|und|aber|sowie|gemessen|erhoben|durchgeführt)\b)"
_PHRASE = rf"(?:\s(?:{_PREP})(?:\s{_TOKEN}){{1,4}}){{0,2}}"
_EN_GAP = rf"(?:\s(?:ever|actually|currently))?{_PHRASE}"
_DE_GAP = rf"(?:\s(?:bisher|bislang|tatsächlich|derzeit|aktuell|jemals))?{_PHRASE}"
_EN_ONLY = r"(?<![\w-])(?<!not )(?<!the )(?:only|solely|exclusively)"
_DE_ONLY = r"(?<![\w-])(?<!nicht )(?:nur|lediglich|ausschlie(?:ß|ss)lich)"
_DE_PASSIVE = r"(?:wurden?|wird|werden)"
_ACTOR = r"\b(?:we|they|the team|the authors|the testers|the study)"
# A preposition may introduce a measured population, or just a condition or schedule.
_POP_DE = (r"(?:bei|für)\s(?!(?:bedarf|hoher last|niedriger last|auslastung|temperaturen?|"
           r"störungen|fehlern|tests?|betrieb|zeitdruck|erfolg|ausfall)\b)")
_POP_EN = (r"(?:for|on)\s(?!(?:(?:mon|tues|wednes|thurs|fri|satur|sun)days?|weekends?|"
           r"demand|request|failure|success|purpose|testing|a schedule)\b)")
_EXCLUSIVE = {
    "en": _compiled(
        rf"{_EN_ONLY}\s{_POP_EN}{_TARGET}\s(?:were|are) measurements taken\b",
        rf"\bmeasurements (?:are|were) taken\s{_EN_ONLY}\s{_POP_EN}{_TARGET}{_TARGET_END}",
        rf"{_ACTOR}\smeasured\s{_EN_ONLY}\s(?:{_POP_EN})?{_TARGET}{_TARGET_END}",
        rf"{_ACTOR}\s{_EN_ONLY}\smeasured\s{_TARGET}{_TARGET_END}",
        rf"{_EN_ONLY}\s{_TARGET}{_PHRASE}\s(?:was|were|is|are|has been|have been){_EN_GAP}\smeasured\b"
        r"(?!\s(?:\w{1,40}ly|once|twice|again)\b)",
        r"\b(?:measurements|metrics|benchmarks|measured values)\s(?:exist|are available|were (?:taken|made|performed))"
        rf"\s{_EN_ONLY}\sfor\s{_TARGET}{_TARGET_END}",
    ),
    "de": _compiled(
        rf"\b(?:maß|maßen|mass|massen)\s{_DE_ONLY}\s{_TARGET}{_TARGET_END}",
        rf"{_DE_ONLY}\s{_POP_DE}{_TARGET}\s{_DE_PASSIVE}\sgemessen\b",
        rf"\bgemessen\s{_DE_PASSIVE}{_DE_GAP}\s{_DE_ONLY}\s(?:{_POP_DE})?{_TARGET}{_TARGET_END}",
        rf"\b(?:{_DE_PASSIVE}|hat|haben){_DE_GAP}\s{_DE_ONLY}\s(?:{_POP_DE})?{_TARGET}{_PHRASE}\sgemessen\b(?!\swerden\b)",
        rf"{_DE_ONLY}\s{_TARGET}{_PHRASE}\sgemessen\s(?:wurden?|wird|worden)\b(?!\ssein\b)",
        rf"{_DE_ONLY}\s{_TARGET}{_PHRASE}\s(?:{_DE_PASSIVE}|ist|sind){_DE_GAP}\sgemessen\b(?!\swerden\b)",
        r"\b(?:messwerte|messungen|messdaten)\s(?:(?:gibt|gab)\ses|existier(?:en|ten)|liegen|lagen|wurden)"
        rf"\s{_DE_ONLY}\sfür\s{_TARGET}{_TARGET_END}",
    ),
}
_ONLY_HINT = re.compile(r"\b(?:only|solely|exclusively|nur|lediglich|ausschlie(?:ß|ss)lich)\b", re.I)
_QUALIFIER = re.compile(rf"\b(?i:{_PREP})((?:\s{_TOKEN}){{1,4}})")
_DENIED = re.compile(
    rf"\b(?:{_WRONG}|not (?:true|correct|right|the case)|nicht der fall),?\s(?:that|dass)\b[^,;:]*$", re.I)
# An amount or frequency restricts how much was measured, not what.
_AMOUNT = re.compile(
    r"\d+(?:[.,/]\d+)*%?|once|twice|one|two|three|four|five|some|few|half|parts?|fractions?|subsets?|samples?|every|each|"
    r"zwei|drei|vier|fünf|einige\w?|wenige\w?|manche\w?|teile?|bruchteil|hälfte|stichproben?|jede\w?|alle", re.I)


_WINDOW = re.compile(
    r"\b(?:initially|originally|previously|currently|so far|at first|later|zunächst|anfangs|ursprünglich|"
    r"früher|derzeit|aktuell|bisher|bislang|später)\b", re.I)
_TERM = {"latenz": "latency", "produktion": "production", "laufzeit": "runtime", "durchsatz": "throughput",
         "speicher": "memory", "größe": "size", "menge": "quantity", "preis": "price"}


def _stemmed(word: str) -> str:
    word = _TERM.get(word.casefold(), word) if not word.isupper() else word
    # Inflection applies to plain words. The last letter of an identifier such as "node-s" is significant.
    plain = len(word) > 4 and word.isalpha() and word[1:].islower()
    return re.sub(r"(?:en|es|e|n|s)$", "", word.casefold()) if plain else word.casefold()


def _target(what: str, language: str) -> str:
    # The complete measured set as one value, or nothing if no specific target is named.
    items = set()
    for item in re.split(r",?\s(?:and|und|sowie)\s|,\s", what):
        words = item.split()
        while len(words) > 1 and words[0] != "A" and words[0].casefold() in _ARTICLES:
            words.pop(0)
        head = words[-1]
        named = len(words) > 1 and words[0].lower() in {"sample", "part", "teil", "stichprobe"}
        if (_POINTING.fullmatch(words[0]) or (not named and _AMOUNT.fullmatch(words[0]))
                or (len(head) > 1 and head in _ARTICLES)):
            return ""
        # A lower-case German word is an adverb here, as in "nur selten gemessen".
        if language == "de" and len(head) > 1 and head.isalpha() and head == head.lower():
            return ""
        items.add(" ".join(map(_stemmed, words)))
    return "only " + "|".join(sorted(items))


def _exclusives(sentence: str) -> Iterator[tuple[str, set[str], set[str]]]:
    # The target has to match as a whole. Qualifiers such as "in production" are kept as separate marks.
    if not _ONLY_HINT.search(sentence):
        return
    for language, patterns in _EXCLUSIVE.items():
        for claim in (m for pattern in patterns for m in pattern.finditer(sentence)):
            before, after = _around(sentence, claim)
            target = _target(claim["what"], language)
            if (not target or not _definitive(sentence, claim) or _HEDGED.search(claim[0])
                    or _HEDGED.match(after.lstrip(" ,(")) or _disputed(before, after) or _DENIED.search(before)):
                continue
            start, end = (at - claim.start() for at in claim.span("what"))
            head, tail = _TURN.split(before)[-1], _TURN.split(after)[0]
            if _BOUNDED.search(head + claim[0] + tail):
                continue
            rest = f"{head}{claim[0][:start]},{claim[0][end:]}{tail}"
            # Preserve a time limit. A contrast in the same sentence can revoke exclusivity.
            limits = {"window " + m[0].casefold() for m in _WINDOW.finditer(before + claim[0] + after)}
            if re.search(r"\b(?:but|however|aber|jedoch)\b", after, re.I):
                limits.add("contrast " + after.casefold())
            yield language, {"exclusive"}, {target} | limits | {
                _stemmed(word) for m in _QUALIFIER.finditer(rest) for word in m[1].split() if word not in _GENERIC}


def _absences(sentence: str) -> Iterator[tuple[str, set[str], set[str]]]:
    # Language, artefact kinds and subject of each unbounded claim that something does not exist.
    if sentence.endswith("?"):
        return
    yield from _exclusives(sentence)
    for language, pattern in _NEVER_MEASURED:
        for m in pattern.finditer(sentence):
            before, after = _around(sentence, m)
            if _definitive(sentence, m) and not _disputed(before, after) and not _BOUNDED.search(sentence):
                yield language, {"measurement"}, _topic(m[1], sentence)
    if not _HINT.search(sentence):
        return
    for language, patterns in _CLAIMS.items():
        for claim in (m for pattern in patterns for m in pattern.finditer(sentence)):
            before, after = _around(sentence, claim)
            if (not _definitive(sentence, claim) or _HEDGED.search(claim[0]) or _HEDGED.match(after.lstrip(" ,("))
                    or _disputed(before, after)):
                continue
            clause = _TURN.split(before)[-1] + claim[0] + _TURN.split(after)[0]
            if not _BOUNDED.search(clause):
                yield language, _kinds(claim["what"]), _topic(claim["what"], clause)


def _absence_marks(excerpts: dict[str, str], salt: str) -> list[list]:
    # Absences that opened passages state, per key: language, artefact code and salted topic marks.
    rows = []
    for key, text in sorted(excerpts.items()):
        for part in _parts(text):
            for language, kinds, topic in _absences(_tidy(part)):
                marks = sorted(_mark(salt, "absence", word) for word in topic)
                rows.extend(row for kind in sorted(kinds) if (row := [key, language, kind, marks]) not in rows)
                if len(rows) >= _MAX_MARKS:
                    return rows[:_MAX_MARKS]
    return rows


def _same_subject(record: dict, row: list, language: str, topic: set[str]) -> bool:
    # Retain every explicit restriction, even when the answer changes language.
    stated, claimed = set(row[3]), {_mark(record.get("absence_salt", ""), "absence", word) for word in topic}
    return stated <= claimed


def _backed(keys: set[str], claim: tuple[str, set[str], set[str]], records: list[dict]) -> bool:
    language, kinds, topic = claim
    opened = [r for r in records if r.get("passages") and (not keys or keys & set(r["passages"]))]
    if any((r.get("scope") or {}).get("dense") for r in opened):
        return True  # An oversized source cannot be judged.
    return all(any(row[2] == kind and (not keys or row[0] in keys) and _same_subject(r, row, language, topic)
                   for r in opened for row in r.get("absences", [])) for kind in kinds)


def unbounded_absence(answer: str, records: list[dict]) -> bool:
    # Whether the answer claims a global absence that no opened passage behind the claim states.
    if not records:
        return False
    cited, parts = _cited(answer), _parts(answer)
    for n, part in enumerate(parts):
        if n + 1 < len(parts) and _CALLED_WRONG.match(parts[n + 1]):
            continue
        keys = _claim_keys(parts, n) or cited
        if any(not _backed(keys, claim, records) for claim in _absences(_tidy(part))):
            return True
    return False
