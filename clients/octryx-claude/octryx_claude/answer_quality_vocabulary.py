"""Word stems, and the English and German terms that name the same subject."""

from __future__ import annotations

import re
import unicodedata

_SUFFIXES = ("ationen", "ations", "ation", "ungen", "ungs", "ung", "ments", "ment", "ings", "ing", "ies",
             "ed", "es", "en", "em", "er", "e", "s", "t", "y")


def _fold(word: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", word.casefold()) if not unicodedata.combining(c))


def _stem(word: str) -> str:
    # Deliberately coarse. A collision can only hide an omission in the wording it affects.
    word = _fold(word)
    if len(word) > 6 and word.startswith("ge") and word.endswith(("t", "en")):
        word = word[2:]
    while suffix := next((s for s in _SUFFIXES if word.endswith(s) and len(word) - len(s) >= 4), ""):
        word = word.removesuffix(suffix)
    return word


# English = German. Words spelled alike in both languages need no entry.
_VOCABULARY = """
runtime = laufzeit; time = zeit; duration = dauer; timeout = zeitüberschreitung; deadline = frist; date = datum
quantity volume amount = menge; amount = betrag; number count = anzahl; size = größe; length = länge; value = wert
price = preis; cost = kosten; currency = währung; tax = steuer; discount = rabatt; payment = zahlung
invoice = rechnung; order = bestellung auftrag; delivery = lieferung; stock inventory = bestand; customer = kunde
latency = latenz; performance = leistung; load = auslastung; memory storage = speicher; usage = nutzung verbrauch
integrity = integrität; security = sicherheit; quality = qualität; availability = verfügbarkeit
consistency = konsistenz; completeness = vollständigkeit; validity = gültigkeit; privacy = datenschutz
access = zugriff zugang; permission authorization = berechtigung; authorization = autorisierung
authentication = authentifizierung; encryption = verschlüsselung; backup = sicherung; retention = aufbewahrung
check = prüfung kontrolle; review = überprüfung; limit threshold = grenze grenzwert; rule = regel
requirement = anforderung; condition = bedingung; approval = freigabe genehmigung; release = veröffentlichung
change = änderung; update = aktualisierung; report = meldung bericht; message = nachricht meldung
error = fehler; failure = ausfall fehler; user = nutzer benutzer; data = daten; file = datei; address = adresse
language = sprache; interface = schnittstelle; environment = umgebung; source = quelle; target goal = ziel
reason = grund begründung; cause = ursache; trigger = anlass auslöser
"""


def _equivalents_by_stem() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for entry in re.split(r"[;\n]", _VOCABULARY.strip()):
        english, german = (side.split() for side in entry.split("="))
        for words, others in ((english, german), (german, english)):
            # Do not translate a shared prefix into an unrelated concept.
            forms = {form for other in others for form in (_fold(other), _stem(other))}
            for word in words:
                found.setdefault(_stem(word), set()).update(forms)
    return found


_EQUIVALENTS = _equivalents_by_stem()


def _known_components(stem: str) -> set[str]:
    if stem in _EQUIVALENTS:
        return {stem}
    # A German compound counts when both ends are known, or when it starts with a long, unmistakable word.
    for end in range(min(len(stem), 48) - 1, 3, -1):
        if stem[:end] in _EQUIVALENTS:
            tails = {stem[end + joint:] for joint in range(3)} & _EQUIVALENTS.keys()
            if tails or end >= 7:
                return {stem[:end]} | tails
    return set()


def _translated(stems: set[str]) -> set[str]:
    # The other language's wording for known stems. Unknown words add nothing and waive nothing.
    return {form for stem in stems for known in _known_components(stem) for form in _EQUIVALENTS[known]}
