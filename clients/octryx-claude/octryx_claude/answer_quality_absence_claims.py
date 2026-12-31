"""English and German wording that claims a measurement, ticket or similar artefact does not exist."""

from __future__ import annotations

import re

# Artefacts whose absence can be claimed. Only these fixed codes and salted topic marks are stored.
_KINDS = {
    "measurement": r"measurements?|metrics?|benchmarks?|"
                   r"[\w-]{0,40}(?:messung(?:en)?|messwerte?n?|messdaten|metrik(?:en)?|kennzahl(?:en)?)",
    "ticket": r"[\w-]{0,40}tickets?",
    "test": r"(?:[\w-]{4,40}|[\w-]{1,40}-)?tests?|[\w-]{0,40}testergebnis(?:se)?",
    "report": r"reports?|logs?|[\w-]{0,40}(?:berichte?|protokolle?)",
    "document": r"documents?|documentation|records?|"
                r"[\w-]{0,40}(?:dokumente?|dokumentation(?:en)?|aufzeichnung(?:en)?|unterlagen)",
    "analysis": r"analys[ei]s|investigations?|[\w-]{0,40}(?:analysen?|untersuchung(?:en)?)",
}
_KIND = {kind: re.compile(pattern, re.I) for kind, pattern in _KINDS.items()}
_ANY_KIND = "|".join(_KINDS.values())
_NOUN = rf"\b(?:{_ANY_KIND})(?![-\w])"
_IS_NOUN = re.compile(_ANY_KIND, re.I)
_STEM = re.compile(
    r"(?:measure|metri[ck]|benchmark|mess(?:ung|wert|daten)|kennzahl|ticket|test|report|log|bericht|protokoll|"
    r"document|dokument|record|aufzeichnung|unterlagen|analys|untersuchung|investigation)\w*$", re.I)

# Words that end a noun phrase, or that turn it into a statement about what is known.
_NO_ADJECTIVE = (
    r"known|documented|recorded|verified|confirmed|available|bekannt\w*|dokumentiert\w*|belegt\w*|bestätigt\w*|"
    r"verfügbar\w*|need|reason|way|no|not|an?|any|the|that|which|this|to|for|of|on|in|at|by|with|from|between|and|or|"
    r"nor|but|so|because|since|is|are|was|were|kein\w*|eine?\w?|de[nmrs]|die|das|dass|für|zu|zu[rm]|im|am|von|vom|mit|"
    r"ohne|und|oder|noch|aber|daher|weil|ist|sind")
_ITEM = rf"(?:(?!(?:{_NO_ADJECTIVE})\b)[\w-]{{2,40}}\s){{0,2}}{_NOUN}"
_JOIN = (r"(?:,?\s(?:and|und)\s(?:no|kein\w{0,2})\s"
         r"|(?:,?\s(?:or|nor|oder|noch)|,)\s(?:(?:no|an?|any|kein\w{0,2}|eine?\w?)\s)?)")
_LIST = rf"(?P<what>{_ITEM}(?:{_JOIN}{_ITEM}){{0,4}})"

_EN_LINK = r"for|of|on|about|in|within|across|from|at|regarding|concerning|covering|behind"
_EN_BREAK = r"(?!\b(?:that|which|who|whether|if|with|without|to|says?|states?|shows?)\b)[^.,!?;:\n]"
_EN_TAIL = rf"(?:\s(?:{_EN_LINK})\b(?:{_EN_BREAK}){{1,80}}?)?"
_EN_NEXT = (rf"(?=\s*(?:[^\w\s]|$)|\s+(?:{_EN_LINK}|and|or|but|so|because|since|as|to|that|which|yet|anywhere|"
            r"either|exists?|currently|today)\b)")
_EN_MADE = r"(?:taken|made|created|performed|conducted|carried out|filed|written|run|produced)"
_DE_BREAK = r"(?!\b(?:dass|ob|wenn|falls|mit|ohne)\b)[^.,!?;:\n]"
_DE_TAIL = (r"(?:\s(?:für|zu[rm]?|über|von|vom|der|des|dazu|hierzu|dafür|hierfür|in|im|bei|beim|bezüglich|mehr)\b"
            rf"(?:{_DE_BREAK}){{0,80}}?)?")
_DE_MADE = r"(?:durchgeführt|erstellt|angelegt|vorgenommen|gemacht|geschrieben|verfasst)"
_KEIN = r"\b(?:kein\w{0,2}|weder(?:\seine?\w?)?)"


def _compiled(*patterns: str) -> tuple[re.Pattern, ...]:
    return tuple(re.compile(pattern, re.I) for pattern in patterns)


_CLAIMS = {
    "en": _compiled(
        r"\bthere(?:['’]s|\s(?:is|are|was|were|exists?|existed|has been|have been))\b"
        rf"(?:{_EN_BREAK}){{0,80}}?\s(?:no|neither(?:\san?)?)\s{_LIST}{_EN_NEXT}",
        rf"\bthere\s(?:is|are|was|were)(?:n['’]t|\snot)\s(?:an?|any)\s{_LIST}{_EN_NEXT}",
        rf"\b(?:no|neither(?:\san?)?)\s{_LIST}{_EN_TAIL}(?:\s(?:currently|ever|actually))?\s"
        rf"(?:exist(?:s|ed)?|(?:was|were|has been|have been)\s(?:ever\s)?{_EN_MADE})\b",
        rf"\b(?:an?|any)\s{_LIST}{_EN_TAIL}\s(?:(?:does|do|did)(?:\snot|n['’]t)\s(?:\w+\s)?exist|"
        rf"(?:is|are|was|were)\smissing|(?:was|were|has|have)\snever\s(?:been\s)?{_EN_MADE})\b",
    ),
    "de": _compiled(
        r"\b(?:es\s(?:gibt|gab)|(?:gibt|gab)\ses|existier(?:t|en|te|ten))\b"
        rf"(?:{_DE_BREAK}){{0,80}}?\s{_KEIN}\s{_LIST}",
        rf"\b(?:liegt|liegen|lag|lagen)\b(?:{_DE_BREAK}){{0,80}}?\s{_KEIN}\s{_LIST}{_DE_TAIL}\svor\b",
        rf"\bwurden?\b(?:{_DE_BREAK}){{0,80}}?\s{_KEIN}\s{_LIST}{_DE_TAIL}\s{_DE_MADE}\b",
        rf"{_KEIN}\s{_LIST}{_DE_TAIL}\s(?:(?:ist|sind|war|waren|wurden?)\s)?"
        rf"(?:existier(?:t|en|te|ten)|gibt|gab|vorhanden|vorlieg(?:t|en)|(?:liegt|liegen)\svor|{_DE_MADE})\b",
        rf"\bfehl(?:t|en|te|ten)\s(?:[\w-]{{1,40}}\s){{0,3}}?{_LIST}",
        rf"\b(?:eine?\w?|jede\w?)\s{_LIST}{_DE_TAIL}\sfehl(?:t|en|te|ten)\b",
    ),
}
_HINT = re.compile(r"\b(?:no|not|neither|never|missing|kein\w*|weder|fehl\w*)\b|n['’]t\b|\bthere['’]s\b", re.I)
