"""A definitive negative implementation claim needs a cited record that states it, even when attributed."""

from __future__ import annotations

import re

from .answer_quality_absence import (
    _ABSENT,
    _DONE,
    _HALTED,
    _INSPECTED,
    _INTENDED,
    _OUTSTANDING,
    _PIECE,
    _THAT,
    _WORK,
    _lacks_proof,
    _left_open,
)
from .answer_quality_patterns import _GAP, _HEDGED, _NEGATED
from .answer_quality_text import _KEY, _WORD, _cited, _revisions, _sentences, prose

_CONTEXT = 400  # Characters inspected on each side of a claim, which bounds the work on untrusted text
# Further source wording for work that was not carried out.
_UNDONE = re.compile(
    r"(?:\b(?:not|never|nicht|nie|niemals)|n['’]t)\s+(?:(?:yet|been|actually|bisher|bislang)\s+){0,3}"
    r"(?:done|completed|finished|started|begun|built|merged|applied|introduced|carried out|erledigt|durchgeführt|"
    r"realisiert|begonnen|gestartet|fertiggestellt|abgeschlossen|gebaut|angewendet|vorgenommen)\b"
    rf"|\b(?:none of|keine[rs]? (?:der|dieser|von))\b[^.!?,;\n]{{0,80}}\b{_DONE}"
    rf"|\b(?:remains?|needs?|has|have) to be {_DONE}"
    rf"|\b(?:muss|müssen) (?:\w+ ){{0,3}}(?:noch|erst) (?:\w+ ){{0,3}}{_DONE}", re.I)
# Removing or disabling something does not show that a plan was never implemented.
_SWITCHED_OFF = re.compile(r"disabled|removed|deaktiviert|entfernt", re.I)
# An option that is off or a missing package is a configuration state, not an implementation claim.
_CONFIGURED = re.compile(r"\b(?:enabled|installed|aktiviert|installiert)$", re.I)
# "Kann nicht umgesetzt werden" states an impossibility or an intention, not a recorded state.
_PASSIVE = re.compile(r"\s+(?:werden|worden sein)\b", re.I)
_PASSIVE_MODAL = re.compile(
    r"\s+werden\s+(?:kann|können|könnte[n]?|soll(?:en|te|ten)?|darf|dürfen|muss|müssen)\b", re.I)
# A remedy that is reported as absent. This is narrower than work that was not carried out.
_UNFIXED = re.compile(
    r"(?:\b(?:not|never|nicht|nie|niemals)|n['’]t)\s+"
    r"(?:(?:yet|been|being|actually|currently|ever|really|fully|completely|entirely|permanently|definitively|finally|"
    r"properly|tatsächlich|bisher|bislang|wirklich|endgültig|dauerhaft|permanent|vollständig|komplett|abschließend|"
    r"abschliessend|nachhaltig|final)\s+){0,3}"
    r"(?:fixed|resolved|solved|behoben|gelöst)(?![-‑–\w])", re.I)
# "Unresolved" alone may describe validity or metadata, so an issue has to be its subject.
_ISSUE = (r"\b(?:issues?|problems?|bugs?|defects?|faults?|errors?|incidents?|(?:grund|kern|haupt)?probleme?|"
          r"fehler|defekte?|störung(?:en)?|vorf[aä]ll(?:e)?)\b")
_ISSUE_SUBJECT = re.compile(_ISSUE + r"[^,;:.]{0,90}$", re.I)
_UNRESOLVED = re.compile(
    _ISSUE +
    r"\s+"
    r"(?:(?:with|in|mit|bei|beim|im)\s+(?:\w+\s+){1,4}?)?"
    r"(?:(?:is|are|was|were|has|have|been|remains?|remained|still|currently|ist|sind|war|waren|bleibt|bleiben|blieb|"
    r"blieben|noch|immer|weiterhin|bisher|bislang|derzeit|aktuell|laut \w+)\s+){0,5}"
    r"(?:unresolved|unsolved|unfixed|ungelöst|unbehoben)(?![-‑–\w])", re.I)
_NONE_OF = re.compile(
    r"\b(?:no|none of(?: the| these)?|not all|kein\w*(?: der| dieser)?|nicht alle)\s+(?:\w+\s+)?$", re.I)
_REMEDIED = re.compile(r"\b(?:fixed|behoben)$", re.I)
_FAILED_ATTEMPT = re.compile(
    r"\b(?:none of (?:the |these )?(?:bugs|issues|defects|problems) (?:were|are|have been) (?:fixed|resolved)|"
    r"could(?: not|n['’]t) be (?:fixed|resolved))\b", re.I)
# "Umgesetzt wurde der Plan nicht", "Implemented it was not": the participle opens the clause and the negation ends it.
# Remedies, configuration states and places ("in production it is not") are not judged by this word order.
_FRONTED = rf"(?!(?:fixed|behoben|installed|installiert|enabled|aktiviert|in|produktiv)\b){_DONE}"
_AUXILIARY = r"(?:ist|sind|war|waren|wurden?|hat|haben|hatten?|is|are|was|were|has|have|had)"
# A further verb or an alternative starts another statement, so the negation no longer belongs to the participle.
_FILLER = (rf"\s+(?!(?:{_AUXILIARY}|kann|können|konnten?|can|could|oder|or|ob|whether|if|dass|that)\b|[-–—])"
           r"[^\s,;:!?]+")
_INVERTED = re.compile(
    r"\b(?P<proven>(?:nachweislich|nachweisbar|belegbar|erwiesenermaßen|erwiesenermassen|demonstrably|verifiably|"
    r"provably)\s+)?(?:(?:tatsächlich|wirklich|bisher|bislang|actually|really|ever)\s+){0,3}"
    rf"{_FRONTED}(?:"
    rf"(?:\s+worden)?\s+{_AUXILIARY}\b(?:{_FILLER}){{1,12}}?\s+(?:nicht|nie|niemals|not|never)"
    rf"|,?\s+(?:it|this|that|these|those|they|the|its|our|their)\b(?:{_FILLER}){{0,10}}?\s+"
    r"(?:(?:is|are|was|were|has|have|had)(?:n['’]t|\s+(?:not|never))|never\s+(?:is|are|was|were|has been|have been))"
    r")(?:\s+(?:worden|been))?(?:\s+(?:yet|so far|at all|to date))?"
    # "Nicht vollständig", "not as planned" and "nicht belegt" negate something narrower.
    r"(?=\s*(?:$|[.,;:!()\[\]\"“”»«–—]|-\s|(?:und|aber|doch|and|but)\b))", re.I)
_OPENING = re.compile(r"(?:^|[,;:(\[–—]|\s-\s|\b(?:und|aber|doch|jedoch|denn|and|but|yet)\b)\W*$", re.I)


def _plain(text: str) -> str:
    text = re.sub(r"[^\S\n]+", " ", re.sub(r"[*`]+", "", text))
    # A wrapped line continues its sentence.
    return re.sub(r"(?<=[\w,]) ?\n ?(?=[a-zäöüß])", " ", text)


def _around(sentence: str, claim: re.Match) -> tuple[str, str]:
    return sentence[max(0, claim.start() - _CONTEXT):claim.start()], sentence[claim.end():claim.end() + _CONTEXT]


def _definitive(sentence: str, claim: re.Match) -> bool:
    prefix, suffix = _around(sentence, claim)
    if _left_open(prefix) or _HEDGED.search(_PIECE.split(prefix)[-1]):
        return False
    if _THAT.match(prefix.lstrip()) and _GAP.search(suffix):
        return False
    return not (_PASSIVE_MODAL.match(suffix) or (_PASSIVE.match(suffix) and _INTENDED.search(prefix)))


def _inversions(sentence: str) -> list[re.Match]:
    return [m for m in _INVERTED.finditer(sentence)
            if _OPENING.search(_around(sentence, m)[0]) and not _HEDGED.search(m[0]) and _definitive(sentence, m)]


_IMPLEMENTATION = re.compile(rf"\b{_WORK}\b", re.I)


def _stopped(sentence: str) -> bool:
    for pattern in (_HALTED, _OUTSTANDING):
        for state in pattern.finditer(sentence):
            if pattern is _OUTSTANDING and not _IMPLEMENTATION.search(sentence):
                continue
            prefix, _ = _around(sentence, state)
            if pattern is _HALTED and (_SWITCHED_OFF.fullmatch(state[0]) or _INTENDED.search(prefix)):
                continue
            if not _NEGATED.search(_PIECE.split(prefix)[-1]) and not _left_open(prefix):
                return True
    return False


def _statements(text: str) -> list[str]:
    text = _KEY.sub("", re.sub(r"https?://\S+", "", _plain(text)))
    return [s for s in _sentences(text) if not s.rstrip().endswith("?")]


def _states_nonimplementation(text: str) -> bool:
    # Whether a source affirms that work was not carried out. Impossibility and missing proof do not.
    # "Nachweislich umgesetzt ist er nicht" may only deny the proof, so it is no explicit report either.
    return any(_stopped(s) or any(_definitive(s, m) for p in (_ABSENT, _UNDONE) for m in p.finditer(s))
               or any(not m["proven"] for m in _inversions(s))
               for s in _statements(text))


def _nonresolutions(sentence: str) -> list[re.Match]:
    # A question of validity can also be "not resolved". Only count such wording for an issue.
    found = [m for m in _UNFIXED.finditer(sentence)
             if (_REMEDIED.search(m[0]) or _ISSUE_SUBJECT.search(_around(sentence, m)[0]))]
    found.extend(_FAILED_ATTEMPT.finditer(sentence))
    found += [m for m in _UNRESOLVED.finditer(sentence) if not _NONE_OF.search(_around(sentence, m)[0])]
    return [m for m in found if _definitive(sentence, m)
            and not _lacks_proof(_PIECE.split(_around(sentence, m)[0])[-1])]


def _states_nonresolution(text: str) -> bool:
    # Pending, planned or missing work does not show that the underlying issue persists.
    return any(map(_nonresolutions, _statements(text)))


def _claims_nonimplementation(sentence: str) -> bool:
    # A claim that an issue is not fixed is judged as a nonresolution instead.
    if sentence.rstrip().endswith("?"):
        return False
    # An ambiguous inversion such as "Nachweislich umgesetzt ist er nicht" also has to be clarified or supported.
    return any(
        _definitive(sentence, m) and not _CONFIGURED.search(m[0]) and not _INSPECTED.match(sentence[m.end():])
        and not _REMEDIED.search(m[0])
        for m in _ABSENT.finditer(sentence)) or any(not _INSPECTED.search(m[0]) for m in _inversions(sentence))


def _claims_nonresolution(sentence: str) -> bool:
    return not sentence.rstrip().endswith("?") and any(
        not _INSPECTED.match(sentence[m.end():]) for m in _nonresolutions(sentence))


def _claim_keys(parts: list[str], index: int) -> set[str]:
    # Keys in the sentence itself, or in a bare reference directly after it.
    if own := _cited(parts[index]):
        return own
    following = parts[index + 1] if index + 1 < len(parts) else ""
    return set() if re.search(_WORD, prose(following)) else _cited(following)


def _lacks_statement(keys: set[str], records: list[dict], marker: str) -> bool:
    revisions = _revisions(keys)
    opened = [r for r in records if r.get("opened") and r.get("scope")
              and (not revisions or revisions & _revisions(r["opened"]))]
    # Search hits alone raise no concern, and an oversized source cannot be judged.
    if not opened or any((r.get(part) or {}).get("dense") for r in opened for part in ("scope", "support")):
        return False
    if marker == "nonresolution":
        return not any(not keys or key in keys for r in opened for key in r.get(marker, []))
    stated = _revisions(k for r in records for k in r.get(marker, []))
    return not (stated & revisions if revisions else stated)


def _unsupported_nonimplementation(answer: str, records: list[dict]) -> bool:
    cited = _cited(answer)
    parts = [part for part in _sentences(_plain(answer)) if part.strip()]
    checks = ((_claims_nonimplementation, "nonimplementation"), (_claims_nonresolution, "nonresolution"))
    return any(claims(prose(part)) and _lacks_statement(_claim_keys(parts, n) or cited, records, marker)
               for n, part in enumerate(parts) for claims, marker in checks)
