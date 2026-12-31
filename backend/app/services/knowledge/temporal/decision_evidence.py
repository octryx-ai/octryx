"""Extract cited decision signals at read time. No assertion becomes durable knowledge by matching a phrase."""

from __future__ import annotations

import re
from datetime import date

from octryx_knowledge.assessment import assess
from octryx_knowledge.consolidation import current_day, history

from ..ledger.errors import InvalidEvidenceRequestError
from .decision_certainty import asserted_text
from .decision_review import review_signals

_DAY = r"\d{4}-\d{2}-\d{2}"
_COMMENT = re.compile(rf"^###\s+.*?\b({_DAY})(?:T|\s|$)")
_START = re.compile(
    rf"\b(?:effective (?:from|on|as of)|with effect from|valid from|gültig (?:ab|von)|mit wirkung (?:ab|vom|zum))"
    rf"\s*:?\s*({_DAY})\b", re.I
)
_END = re.compile(rf"\b(?:valid through|gültig bis einschließlich|gültig bis einschliesslich)\s*:?\s*({_DAY})\b", re.I)
_UNTIL = re.compile(rf"\b(?:valid until|gültig bis|bis|until)\s*:?\s*({_DAY})\b", re.I)
_WITHDRAWN = (
    r"rolled back|reverted|disabled|superseded|replaced|withdrawn|revoked|rescinded|retracted|"
    r"zurückgerollt|deaktiviert|abgelöst|ersetzt|widerrufen|aufgehoben|zurückgezogen"
)
_NEGATIVE = re.compile(
    r"(?:\bnot|\bcannot|\bnever|n['’]t|\bnicht) (?:\w+ ){0,3}(?:implemented|deployed|umgesetzt|decided|entschieden|"
    rf"{_WITHDRAWN})\b", re.I
)
_PENDING = re.compile(
    r"\b(?:will be|would be|to be|if|once|wenn|soll|wird) (?:\w+ ){0,3}"
    rf"(?:implemented|deployed|decided|umgesetzt|entschieden|{_WITHDRAWN})\b", re.I
)
# Narrower than _NEGATIVE: "not valid and replaced by Y" still reports a replacement.
_NOT_WITHDRAWN = re.compile(
    r"(?:\bnot|\bcannot|\bnever|n['’]t|\bnicht) (?:(?!(?:and|but|und|aber|mehr)\b)\w+ ){0,3}"
    rf"(?:{_WITHDRAWN})\b", re.I
)
_ROLES = {
    "open": (
        r"still needs?|to be (?:decided|confirmed|clarified)|need to rethink|"
        r"pending decision|noch offen|zu klären|ungeklärt"
    ),
    "limitation": (
        r"not (?:(?:yet|currently|been|being) )*(?:support\w*|implemented|deployed|"
        r"approved|available|possible)|cannot be (?:implemented|deployed|used)|"
        r"nicht (?:umgesetzt|unterstützt|freigegeben)"
    ),
    "supersession": (
        r"superseded by|no longer valid|replaced by|abgelöst durch|ersetzt durch|nicht mehr gültig|"
        r"rolled back|reverted|was disabled|zurückgerollt|rückgängig gemacht|wurde deaktiviert|"
        r"withdrawn|withdrew|revoked|rescinded|retracted|no longer applies|"
        r"decided to (?:withdraw|revoke|rescind|retract|revert|roll back)|"
        r"widerruf|widerrufen|aufgehoben|zurückgezogen"
    ),
    # Only observed outcomes tied to a change. "Reduced the timeout to 5" is an action, not an effect.
    "effect": (
        r"(?:change|fix|rollout|deployment|migration) (?:\w+ ){0,3}(?:resulted in|led to|improved|eliminated)|"
        r"after (?:the |this )?(?:change|fix|rollout|deployment|migration)\b.{0,80}?"
        r"(?:dropped|fell|decreased|improved|no longer)|"
        r"no longer (?:occurs|occurred|observed)|measured (?:effect|improvement|reduction)|"
        r"nach (?:der|dem) (?:änderung|umstellung|einführung|migration)\b.{0,80}?"
        r"(?:gesunken|verbessert|verringert|nicht mehr auf)|nicht mehr aufgetreten"
    ),
    "ineffective": (
        r"(?:no|without) (?:(?:measurable|observable|noticeable) )?(?:effect|improvement)|"
        r"did(?: not|n['’]t) (?:help|improve|reduce)|"
        r"keine (?:(?:messbare|erkennbare) )?(?:wirkung|verbesserung)|wirkungslos"
    ),
    "workaround": r"workaround|temporary fix|for now|vorläufig|übergangslösung",
    "proposal": (
        r"acceptance criteria|planned|propos\w*|should|plan to|must|requirement|"
        r"mandatory|vorschlag|geplant|sollte|akzeptanzkriterien"
    ),
    "implementation_report": (
        r"applied (?:a |the )?(?:fix|patch|change)|was (?:deployed|implemented|set)|we (?:deployed|"
        r"enabled)|implemented|has been deployed|wurde (?:gesetzt|umgesetzt|eingeführt)"
    ),
    "choice": r"we (?:chose|decided)|decision:|decided to|wir haben uns|entschieden|beschlossen",
    "alternative": r"alternative\w*|instead of|rather than|not an option|anstelle|statt|keine option",
    "mechanism": (
        r"if .{1,100}, .{1,90}(?:fail[s]?|deletes?|removes?|resets?|loses?|missing|invalid|retries)|"
        r"wenn .{1,100}, .{1,90}(?:fehlt|löscht|verliert|scheitert)"
    ),
    "reason": (
        r"because|in order to|due to|caused by|the cause|too (?:small|large)|prevent|"
        r"(?:reason|rationale|ursache|begründung)\s*:\s*(?=\w)|"
        r"therefore|so that|weil|damit|deshalb|infolge|aufgrund"
    ),
}
_REPORTED = (
    "choice", "implementation_report", "workaround", "supersession", "limitation", "effect", "ineffective", "reason",
)
_PATTERNS = {role: re.compile(rf"(?<!\w)(?:{pattern})(?!\w)", re.I) for role, pattern in _ROLES.items()}


def parse_day(value: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, str) and re.fullmatch(_DAY, value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise InvalidEvidenceRequestError()


def _day(match):
    try:
        return parse_day(match[1]) if match else None
    except InvalidEvidenceRequestError:
        return None


def _validity(start, end, as_of):
    if start and end and start > end:
        return "inconsistent"
    if not as_of:
        return "not_assessed"
    if start and as_of < start:
        return "not_yet_effective"
    if end and as_of > end:
        return "expired"
    return "within_stated_interval" if start and end else "unknown"


_EDITORIAL = re.compile(
    r"\breplaced by (?:the )?(?:current|latest|new|updated) comment\b|"
    r"\bdurch (?:den )?(?:aktuellen|neuen) kommentar ersetzt\b",
    re.I,
)


def _asserted_roles(line):
    roles = [role for role, pattern in _PATTERNS.items() if pattern.search(line)]
    if negative := _NEGATIVE.search(line):
        decision = negative[0].casefold().endswith(("decided", "entschieden"))
        roles.append("open" if decision else "limitation")
        roles = [r for r in roles if r not in {"choice", "implementation_report", "workaround", "supersession"}]
    elif _PENDING.search(line):
        roles = [r for r in roles if r not in {"choice", "implementation_report", "workaround", "supersession"}]
        roles.append("proposal")
    elif "limitation" in roles or "proposal" in roles:
        roles = [r for r in roles if r not in {"implementation_report", "workaround", "choice"}]
    # "Withdrawn because it was not implemented" negates the implementation, not the withdrawal.
    asserted = _PENDING.sub(" ", _NOT_WITHDRAWN.sub(" ", line))
    if "supersession" not in roles and _PATTERNS["supersession"].search(asserted):
        roles.append("supersession")
    # An expected or denied outcome is not an observed one.
    if {"ineffective", "proposal", "limitation"}.intersection(roles):
        roles = [r for r in roles if r != "effect"]
    return list(dict.fromkeys(roles))


def _classify(line, asserted):
    # An edit marker replaces the comment, not the decision described in it.
    line, asserted = (_EDITORIAL.sub(lambda m: " " * len(m[0]), text) for text in (line, asserted))
    roles = _asserted_roles(asserted)
    if asserted != line:
        roles += [r for r in _asserted_roles(line) if r not in _REPORTED]
        if any(asserted[m.start():m.end()] != m[0] for r in _REPORTED for m in _PATTERNS[r].finditer(line)):
            roles.append("open")
    return list(dict.fromkeys(roles))


def _excerpts(line):
    # Emit separate windows for distant statements. Never borrow dates outside a cited window.
    patterns = (*_PATTERNS.values(), _START, _END, _UNTIL, _NEGATIVE, _PENDING)
    positions = sorted({m.start() for pattern in patterns for m in pattern.finditer(line)})
    end = 0
    for position in positions:
        if position >= end:
            start = max(end, position - 95)
            end = start + 300
            yield slice(start, end)


def _date_state(excerpt, recorded, start, end, validity):
    if validity == "inconsistent":
        return "contradictory"
    matches = [m for pattern in (_START, _END, _UNTIL) for m in pattern.finditer(excerpt)]
    if any(_day(m) is None for m in matches):
        return "invalid"
    if recorded:
        return "recorded"
    return "effective_only" if start or end else "undated"


def mentions_withdrawal(key, text):
    return any("supersession" in row["signals"] for row in passage_signals(key, text, None))


def passage_signals(key, text, as_of):
    recorded = None
    lines = text.splitlines()
    skip = False
    for index, line in enumerate(lines):
        if skip:
            skip = False
            continue
        if line.startswith("## "):
            recorded = None
        if line.startswith("### "):
            header = _COMMENT.search(line)
            recorded = _day(header)
            if recorded:
                line = line[header.end():].strip()
        line = line.strip()
        if index + 1 < len(lines):
            following = lines[index + 1].strip()
            if line.startswith(("# ", "// ", "-- ")) and following.startswith(line.split()[0] + " "):
                line += "\n" + following
                skip = True
            elif _classify(line, asserted_text(line)) and any(p.match(following) for p in (_START, _END, _UNTIL)):
                line += "\n" + following
                skip = True
        for clause in re.split(r";\s+(?!valid |gültig |effective )", line, flags=re.I):
            certain = asserted_text(clause)
            for window in _excerpts(clause):
                excerpt, asserted = clause[window], certain[window]
                roles = _classify(excerpt, asserted)
                start, end = _day(_START.search(asserted)), _day(_END.search(asserted))
                ambiguous = _day(_UNTIL.search(asserted)) if not end else None
                end = end or ambiguous
                if not roles and not (start or end):
                    continue
                validity = _validity(start, end, as_of)
                if ambiguous and as_of == ambiguous and validity == "within_stated_interval":
                    validity = "unknown"
                # Two start dates in one statement: choosing either would invent an interval.
                if len({m[1] for m in _START.finditer(asserted)}) > 1:
                    validity = "inconsistent"
                yield {
                    "evidence_key": key, "signals": roles or ["validity"],
                    "excerpt": excerpt, "recorded_on": str(recorded) if recorded else None,
                    "valid_from": str(start) if start else None, "valid_through": str(end) if end else None,
                    "validity": validity,
                    "date_state": _date_state(asserted, recorded, start, end, validity),
                    "recorded_after_cutoff": bool(as_of and recorded and recorded > as_of),
                }


def decision_context(passages, *, as_of=None, observed_on=None, limit=8):
    # Assess passages for ``as_of``, as known on ``observed_on``. Equal days and passages give equal results.
    observed_on = observed_on or current_day()
    candidates = []
    seen = set()
    # A neighbour can arrive after every direct hit. Rank it with its own revision.
    ranks = {}
    for key, text in passages:
        ranks.setdefault(key.partition(":")[0], len(ranks))
        for row in passage_signals(key, text, as_of):
            identity = (key.partition(":")[0], row["recorded_on"], row["excerpt"])
            if identity not in seen:
                seen.add(identity)
                candidates.append(row)
    if not candidates:
        return None
    chronology = history(candidates, ranks, observed_on)
    # Assess every candidate, so the display limit below cannot hide a withdrawal.
    assessment = assess(candidates, ranks, as_of=as_of, observed_on=observed_on)
    priority = {"mechanism", "limitation", "open", "workaround", "supersession", "implementation_report", "choice"}
    candidates.sort(key=lambda r: (
        r["recorded_after_cutoff"], ranks[r["evidence_key"].partition(":")[0]] >= 3,
        r["signals"] == ["validity"],
        not (r["valid_from"] or r["valid_through"] or priority.intersection(r["signals"])),
        not {"mechanism", "reason"}.intersection(r["signals"]),
        ranks[r["evidence_key"].partition(":")[0]],
    ))
    # Reserve space for distinct passages before repeating a single long table or list.
    unique = {}
    for row in candidates:
        unique.setdefault(row["evidence_key"], row)
    first = list(unique.values())
    selected = (first + [r for r in candidates if unique[r["evidence_key"]] is not r])[:limit]
    selected.sort(key=lambda r: (r["recorded_on"] is None, r["recorded_on"] or ""))
    return {
        "assessment": assessment,
        **({"chronology": chronology} if chronology else {}),
        "review": review_signals(selected, ranks, observed_on),
        "basis": "excerpt_signals_only",
        "coverage": {"complete": False, "limits": ["provided_passages_only"]},
        "as_of": str(as_of) if as_of else None,
        "observed_on": str(observed_on),
        "guidance": (
            "Signals are hints. Read the evidence_key and check later comments. Cite the specific passage "
            "for each claim, including neighbours, rather than repeating the search hit. "
            "A proposal, acceptance criterion or closed ticket is "
            "not proof of deployment. Report unresolved alternatives and missing rationale. Dates of comments "
            "are not validity dates. Undated evidence cannot establish historical state. This is a partial view."
        ),
        "signals": selected, "truncated": len(candidates) > limit,
    }
