"""Missing evidence leaves implementation open. It does not show that something was not implemented."""

from __future__ import annotations

import re

from .answer_quality_patterns import _GAP, _HEDGED, _NEGATED, _REPORTER, _SOURCE
from .answer_quality_text import _WORD, _sentences

# In "not live tested", live describes the check rather than the rollout.
_CHECK = r"(?:geprüft|überprüft|getestet|verifiziert|validiert|checked|tested|verified|validated)"
_DONE = (r"(?:implemented|deployed|rolled out|fixed|installed|enabled|shipped|released|in production|"
         r"umgesetzt|implementiert|ausgerollt|eingespielt|behoben|installiert|aktiviert|eingeführt|eingerichtet|"
         rf"in betrieb|in produktion|produktiv|live(?!\s+{_CHECK}\b))(?![-‑–\w])")
_WORK = r"(?:implementation|roll-?out|deployment|umsetzung|implementierung|ausrollung)"
_ABSENT = re.compile(
    rf"(?:\b(?:not|never|nicht|nie|niemals)|n['’]t)\s+"
    rf"(?:(?:yet|been|being|actually|currently|ever|tatsächlich|bisher|bislang|wirklich)\s+){{0,3}}{_DONE}"
    r"|\b(?:unimplemented|undeployed)\b"
    rf"|\b(?:there (?:is|was) no|es gibt keine?|es gab keine?) {_WORK}(?=\s*(?:[.,;!]|$))"
    rf"|\bno {_WORK} (?:took place|happened|occurred|exists)\b"
    rf"|\b{_WORK} (?:did not|didn['’]t|never) (?:happen(?:ed)?|occur(?:red)?|take place|took place)\b"
    rf"|\b(?:keine?|{_WORK}\b[^.!?,\n]{{0,40}}\b(?:nicht|nie)) (?:{_WORK} )?(?:erfolgt|stattgefunden)\b", re.I)
# These source statements also support a negative implementation claim.
_OUTSTANDING = re.compile(
    r"\b(?:pending|outstanding|not started|still open|won['’]?t ?fix|noch offen|steh(?:t|en) (?:noch )?aus|"
    r"ausstehend\w*)\b", re.I)
_HALTED = re.compile(
    r"\b(?:rejected|abandoned|cancell?ed|reverted|rolled back|withdrawn|disabled|removed|"
    r"verworfen|abgelehnt|abgebrochen|zurückgenommen|zurückgerollt|zurückgezogen|deaktiviert|entfernt)\b", re.I)
# A plan to remove something, or an option to disable it, records no halted work.
_INTENDED = re.compile(
    r"\b(?:will|shall|should|must|can|could|may|might|would|(?<!had )to be|soll(?:en|te|ten)?|muss|müssen|"
    r"kann|können|könnte[n]?|würde[n]?)\b[^,;:]*$", re.I)
_UNRECORDED = re.compile(
    r"\bno (?:\w+ ){1,4}(?:documented|recorded|found|mentioned|verified)\b|\b(?:mentions|contains|shows|lists) no\b"
    r"|\b(?:absence|lack) of (?:\w+ )?(?:evidence|proof|documentation|records?)\b|\black(?:s|ing) (?:evidence|proof)\b"
    r"|\b(?:evidence|proof|documentation) is (?:missing|absent|lacking)\b"
    r"|\bkeine?\w? (?:\w+ ){1,4}(?:dokumentiert|belegt|gefunden|vermerkt|erwähnt|nachgewiesen)\b"
    r"|\b(?:erwähnt|nennt|dokumentiert|belegt|enthält) keine?\w?\b"
    r"|\b(?:nachweis|beleg)\w* fehl(?:t|en)\b|\bfehl(?:t|en) (?:\w+ ){0,2}(?:nachweis|beleg)\w*", re.I)
_OTHER_GAP = re.compile(
    r"\b(?:reasons?|rationale|causes?|why|motives?|when|dates?|grund|gründe|begründung|ursachen?|warum|wann|datum)\b",
    re.I)
_INFERRED = re.compile(r"\b(?:inference|inferred|infer|inferenz|abgeleitet|ableitung|schlussfolgerung)\b", re.I)
_CONCLUDES = re.compile(
    r"\b(?:so|therefore|thus|hence|consequently|conclusion|conclude|daher|deshalb|somit|folglich|demnach|daraus|"
    r"fazit|damit (?:ist|sind|gilt|gelten|wurden?|bleibt)|(?:ist|sind|gilt|gelten|wurden?|bleibt) damit)\b", re.I)
_SINCE = re.compile(r"\b(?:because|since|as|given|weil|da|denn)\b", re.I)
_PIECE = re.compile(r"[,;:]|\b(?:and|but|so|therefore|thus|hence|und|aber|daher|deshalb|somit|folglich)\b", re.I)
_THAT = re.compile(r"\b(?:that|dass)\b", re.I)
_OPEN = re.compile(
    r"\b(?:whether|ob|if|unless|wenn|falls|sofern)\b[^,;:]*$"
    r"|(?:\b(?:not|never|cannot)|n['’]t)\s+(?:\w+\s+)?"
    r"(?:mean|prove|imply|show|establish|indicate|demonstrate|confirm|say|state)\b[^,;:]*$", re.I)
_REFUTED = re.compile(r"\b(?:wrong|incorrect|unknown|unclear|unproven|falsch|unzulässig|unklar|unbelegt)\b", re.I)
_EQUATES = re.compile(r"\b(?:means|implies|bedeutet|heißt|heisst)\s*$", re.I)
_INSPECTED = re.compile(
    r"\s*(?:in|within) (?:the |this |these |de[nmr] |diese[nmr] )?"
    r"(?:reviewed|inspected|opened|checked|searched|geprüfte|geöffnete|durchsuchte|untersuchte)\w?\b", re.I)


def _left_open(prefix: str) -> bool:
    # Whether the words before a negative claim deny it or leave it open.
    if (scope := _OPEN.search(prefix)) and not _CONCLUDES.search(scope[0]):
        return True
    links = list(_THAT.finditer(prefix))
    if not links or _PIECE.search(prefix[links[-1].end():]):
        return False
    head = _PIECE.split(prefix[:links[-1].start()].rstrip(" ,"))[-1]
    return bool(_NEGATED.search(head) or _REFUTED.search(head)) and not _EQUATES.search(head)


def _lacks_proof(text: str) -> bool:
    # A missing reason or date says nothing about implementation evidence.
    return any((_GAP.search(piece) or _UNRECORDED.search(piece)) and not _OTHER_GAP.search(piece)
               for piece in _PIECE.split(text))


def _rests_on_gap(sentence: str, claim: re.Match, before: list[str]) -> bool:
    prefix, suffix = sentence[:claim.start()], sentence[claim.end():]
    nearest = _PIECE.split(prefix)[-1]
    if (_left_open(prefix) or _INSPECTED.match(suffix)
            or any(p.search(nearest) for p in (_HEDGED, _SOURCE, _REPORTER))):
        return False
    if _INFERRED.search(prefix) or _lacks_proof(prefix):
        return True
    if (since := _SINCE.search(suffix)) and _lacks_proof(suffix[since.end():]):
        return True
    if _SOURCE.search(sentence):
        return False
    # An explicit conclusion may refer further back than the preceding sentence.
    return any(map(_lacks_proof, before if _CONCLUDES.search(prefix) else before[-1:]))


def _reports_absence(sentences: list[str]) -> bool:
    return any(_OUTSTANDING.search(s)
               or any(not _INTENDED.search(s[:m.start()]) for m in _HALTED.finditer(s))
               or any(not _left_open(s[:m.start()]) for m in _ABSENT.finditer(s))
               for s in sentences)


def _assumes_absence(answer: str, records: list[dict]) -> bool:
    sources = [r[part] for r in records for part in ("scope", "support") if r.get(part)]
    if not records or any(s.get("dense") or s.get("unimplemented") for s in sources):
        return False
    text = re.sub(r"[^\S\n]+", " ", re.sub(r"[*`]+", "", answer))
    parts = [part for part in _sentences(text) if re.search(_WORD, part)]
    return any(_rests_on_gap(part, claim, parts[max(0, n - 3):n])
               for n, part in enumerate(parts) if not part.rstrip().endswith("?")
               for claim in _ABSENT.finditer(part))
