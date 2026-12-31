"""English and German words for the operation that a stated cadence belongs to."""

from __future__ import annotations

import re

_OPERATIONS = {
    "check": r"(?:re)?check\w*|poll(?:s|ed|ing)?|\w{0,12}prüf\w*|abfrag\w*|abgefragt|fragt",
    "load": r"(?:re)?load\w*|(?:nach|neu)?(?:ge)?lad(?:en|e\w*)|lädt",
    "sync": r"sync\w*|(?:ab)?gleicht|abgeglichen",
    "refresh": r"refresh\w*|updat\w*|aktualisier\w*",
    "save": r"sav(?:e|es|ed|ing)|writes?|written|(?:ge)?speichert|geschrieben|schreibt",
    "send": r"sends?|sent|sending|sendet|gesendet|senden|verschickt",
    "delete": r"delet\w*|remov\w*|gelöscht|löscht|löschen|entfernt",
    "run": r"runs?|running|execut\w*|läuft|laufen|ausgeführt",
}
_OPERATION = {name: re.compile(rf"\b(?:{pattern})\b", re.I) for name, pattern in _OPERATIONS.items()}


def _operation(text: str) -> str:
    # "The check runs" names one operation. Two specific ones leave the cadence ambiguous.
    found = [name for name, pattern in _OPERATION.items() if pattern.search(text)]
    if len(found) > 1 and "run" in found:
        found.remove("run")
    return found[0] if len(found) == 1 else ""
