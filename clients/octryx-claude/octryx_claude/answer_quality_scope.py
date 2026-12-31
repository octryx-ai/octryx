from __future__ import annotations

import re

from .answer_quality_absence import _reports_absence
from .answer_quality_causes import _cause_marks, _overstates_cause
from .answer_quality_intervals import _cadence_conflict, _cadence_marks
from .answer_quality_patterns import (
    _ACTION,
    _ALL_FIELDS,
    _CADENCE,
    _CAUSAL,
    _CONFIRMED,
    _DURATION,
    _FIELD,
    _HEDGED,
    _LOCATION,
    _MANUAL,
    _METRIC,
    _NEGATED,
    _PAST,
    _PLANNED,
    _PROCESS,
    _ROLLED,
    _ROLLOUT,
    _SHARED,
    _SINGLE,
    _UNPROVEN,
    _VALUE,
)
from .answer_quality_text import _KEY, _clauses, _conditional, _digest, _revisions, _sentences

_MAX_TEXT, _MAX_FACTS = 200_000, 256
_SETTING = re.compile(
    r"""(?im)^[ \t]*["']?[\w.-]{1,96}["']?[ \t]*[:=][ \t]*["']?"""
    r"""(\d+(?:\.\d+)?[ \t]*[a-z%]{0,10})["']?[ \t]*[,;]?[ \t]*$"""
)
_DENIED_SETTING = re.compile(
    r"\b(?:wert|value|setting|limit|einstellung)\s+(?:von |of )?[\x60'\"*]*"
    r"(\d+(?:\.\d+)?[ \t]*[a-z%]{0,10})"
    r"[\x60'\"*]*\s+(?:selbst |itself )?(?:ist nicht (?:belegt|dokumentiert)|is (?:not documented|undocumented))\b",
    re.I,
)


def _exclusive_location(line: str) -> bool:
    if line.rstrip().endswith("?"):
        return False
    text = re.sub(r"`[^`\n]+`", " ", line)
    match = _LOCATION.search(text)
    # Negation of a later operation does not apply to the location claim.
    return bool(match and not _NEGATED.search(text[:match.end()]) and not _ACTION.search(text))


def _mark(salt: str, kind: str, value: str) -> str:
    return _digest(f"{salt}{kind}:{value}")[:16]


def _durations(text: str, salt: str) -> set[str]:
    found = set()
    for number, unit in _DURATION.findall(text):
        unit = unit.lower()
        scale = (3600 if unit.startswith(("h", "st")) else 60 if unit.startswith("m")
                 else 86400 if unit.startswith(("t", "d")) else 604800 if unit.startswith("w") else 1)
        found.add(_mark(salt, "duration", str(round(float(number.replace(",", ".")) * scale, 3))))
    return found


def _values(text: str, salt: str) -> set[str]:
    found = set()
    for number, unit in _VALUE.findall(text):
        unit = unit.lower()
        if unit in {"percent", "prozent"}:
            unit = "%"
        elif unit.startswith("milli"):
            unit = "ms"
        elif unit != "ms" and not re.fullmatch(r"%|[kmgt]i?b", unit):
            unit = "count"
        found.add(_mark(salt, "value", f"{float(number.replace(',', '.'))}{unit}"))
    return found


def _fields(text: str, salt: str) -> set[str]:
    return {_mark(salt, "field", (quoted or plain).casefold()) for quoted, plain in _FIELD.findall(text)}


def _claims_rollout(text: str) -> bool:
    return bool(_ROLLED.search(text)) and not any(p.search(text) for p in (_PLANNED, _NEGATED, _MANUAL))


def _setting_marks(pattern, text: str, salt: str) -> set[str]:
    return {_mark(salt, "setting", "".join(value.split())) for value in pattern.findall(text)}


def _cadence_pairs(text: str, salt: str) -> set[tuple[str, str]]:
    # A table may give distinct intervals for checking and execution on the same row.
    pairs = set()
    columns = None
    for line in text.splitlines():
        if not line.startswith("|") or len(line) > 2048:
            columns = None
            continue
        cells = line.strip("|").replace("||", "|").split("|") if line.startswith("||") else line.strip("|").split("|")
        checks = [i for i, cell in enumerate(cells) if re.search("poll|check|abfrag|prüf", cell, re.I)]
        actions = [i for i, cell in enumerate(cells) if re.search("load|laden|execute|ausführ", cell, re.I)]
        if checks or actions:
            columns = (checks[0], actions[0]) if len(checks) == len(actions) == 1 else None
        if columns and max(columns) < len(cells):
            left, right = (_durations(cells[i], salt) for i in columns)
            if len(left) == len(right) == 1 and left != right:
                pairs.add((next(iter(left)), next(iter(right))))
    return pairs


def scope(text: str, salt: str) -> dict:
    if len(text) > _MAX_TEXT:
        return {"dense": True}
    cadences = _cadence_marks(text, salt)  # Needs the passage labels that are removed below.
    # Collapsed whitespace keeps matching linear on untrusted text.
    text = re.sub(r"[^\S\n]+", " ", _KEY.sub("", re.sub(r"https?://\S+", "", text)))
    shared = single_action = False
    conditional = manual = planned = rolled = unproven = confirmed = False
    metric, other, loose, names, pairs = set(), set(), set(), set(), set()
    for sentence in _sentences(text):
        shared |= bool(_SHARED.search(sentence))
        single_action |= bool(_SINGLE.search(sentence) and _ACTION.search(sentence))
        conditional |= _conditional(sentence)
        doubt = bool(_UNPROVEN.search(sentence))
        unproven |= doubt
        confirmed |= not doubt and bool(_CONFIRMED.search(sentence)) and not _NEGATED.search(sentence)
        fields, values = _fields(sentence, salt), _values(sentence, salt)
        names |= fields
        if fields and not _ALL_FIELDS.search(sentence):
            pairs |= {(value, field) for value in values for field in fields}
        else:
            loose |= values
        for clause in _clauses(sentence):
            future = bool(_PLANNED.search(clause))
            manual |= (not future and bool(_MANUAL.search(clause) and _PAST.search(clause))
                       and not _NEGATED.search(clause))
            planned |= future and bool(_ROLLOUT.search(clause))
            rolled |= _claims_rollout(clause)
            measured = _METRIC.search(clause) and _CADENCE.search(clause) and not _PROCESS.search(clause)
            (metric if measured else other).update(_durations(clause, salt))
    if max(map(len, (metric, other, loose, names, pairs))) > _MAX_FACTS:
        return {"dense": True}
    cadence_pairs = _cadence_pairs(text, salt)
    settings = sorted(_setting_marks(_SETTING, text, salt))[:_MAX_FACTS]
    return {"shared": shared, "single_action": single_action,
            "conditional": conditional, "settings": settings, "cadence_pairs": sorted(cadence_pairs)[:_MAX_FACTS],
            "cadences": cadences, "manual_only": manual and planned,
            "rolled": rolled, "unproven": unproven, "confirmed": confirmed,
            "metric": sorted(metric), "other": sorted(other), "loose": sorted(loose), "names": sorted(names),
            "pairs": sorted(map(list, pairs)),
            **_cause_marks(_sentences(text)), "unimplemented": _reports_absence(_sentences(text))}


def _scope_findings(answer: str, cited: set[str], records: list[dict], salt: str) -> list[str]:
    # Only passages from cited documents raise a concern. Everything retrieved this turn can excuse one.
    sources = [r[part] for r in records for part in ("scope", "support") if r.get(part)]
    claims = [r["scope"] for r in records if r.get("opened") and r.get("scope")
              and (not cited or _revisions(cited) & _revisions(r["opened"]))]
    if not claims or any(s.get("dense") for s in sources):
        return []

    def merged(name: str, group: list[dict]) -> set:
        return {tuple(v) if isinstance(v, list) else v for s in group for v in s[name]}

    metric = merged("metric", claims) - merged("other", sources)
    names, pairs = merged("names", sources), merged("pairs", sources)
    measured = {value for value, _ in merged("pairs", claims)} - merged("loose", sources)
    manual_only = any(s["manual_only"] for s in claims) and not any(s["rolled"] for s in sources)
    unproven = (any(s["unproven"] for s in claims) and not any(s["confirmed"] for s in sources)
                and not _UNPROVEN.search(answer))
    paired = {first for claim in claims for first, _ in claim.get("cadence_pairs", [])}
    issues = set()
    if any(s.get("shared") and s.get("single_action") for s in claims) and any(
        _exclusive_location(line) for line in _sentences(answer)
    ):
        issues.add("exclusive_scope")
    assigned = {mark for claim in claims for mark in claim.get("settings", [])}
    if assigned & _setting_marks(_DENIED_SETTING, answer, salt):
        issues.add("setting_scope")
    for sentence in _sentences(answer):
        if sentence.rstrip().endswith("?"):
            continue
        if manual_only and _claims_rollout(sentence):
            issues.add("rollout_scope")
        # A negated explanation does not negate a preceding affirmative causal claim.
        if unproven and (cause := _CAUSAL.search(sentence)):
            prefix = sentence[:cause.end()]
            if not (_NEGATED.search(prefix) or _HEDGED.search(prefix) or _conditional(sentence)
                    or re.match(r"\s+(?:not|never|nicht|kein\w*)\b", sentence[cause.end():], re.I)):
                issues.add("causal_scope")
        if _NEGATED.search(sentence):
            continue
        if any(_PROCESS.search(c) and _CADENCE.search(c) and not _METRIC.search(c) and _durations(c, salt) & metric
               for c in _clauses(sentence)):
            issues.add("interval_scope")
        if paired and re.search(r"\b(?:loads?|reloads?|lädt|laden|nachladen|ausgeführt|executes?)\b", sentence, re.I):
            normalized = re.sub(r"\b(?:pro|per|a|jede|each) (minute|stunde|hour)\b", r"1 \1", sentence, flags=re.I)
            if _durations(normalized, salt) & paired and not re.search(r"check|prüf|abfrag|poll", sentence, re.I):
                issues.add("interval_scope")
        fields = _fields(sentence, salt)
        for value in _values(sentence, salt) & measured:
            supported = any((value, field) in pairs for field in fields)
            if _ALL_FIELDS.search(sentence) or (fields & names and not supported):
                issues.add("measure_scope")
    if _cadence_conflict(answer, cited, records, salt):
        issues.add("interval_scope")
    # A confirmation about an uncited document cannot verify the cited cause.
    causal_sources = [*claims, *(r["support"] for r in records if r.get("support")
                               and (not cited or _revisions(r["keys"]) <= _revisions(cited)))]
    if "causal_scope" not in issues and _overstates_cause(answer, claims, causal_sources):
        issues.add("cause_attribution")
    return sorted(issues)
