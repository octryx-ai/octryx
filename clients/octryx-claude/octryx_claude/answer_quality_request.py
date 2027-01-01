from __future__ import annotations

import contextlib
import re
from pathlib import Path

from .answer_quality_parts import request_parts
from .answer_quality_rules import _ATTRIBUTION, _INTERPRET, _READING, _SCOPE, _brevity
from .state import write_private_json

_BRIEF = "Octryx Knowledge:"
_WHY = re.compile(r"\b(?:why|rationale|warum|wieso|weshalb|begründung)\b", re.I)
_SCENARIO = re.compile(
    r"\b(?:what (?:would |will |could )?happen\w*|what if|"
    r"was (?:würde|passiert|geschieht)|was wäre wenn)\b", re.I)
# Adds first-attempt guidance only. It never sets a review flag, so it cannot request a revision.
_CONDITIONAL_QUESTION = re.compile(
    r"\bwas wäre,? wenn\b|\b(?:if|unless|wenn|falls|sofern)\b(?:[^.!?\n]|\.(?=\w)){0,300}\?", re.I)


def word_limit(prompt: str) -> int:
    explicit = re.search(
        r"\b(?:max\.?|maximum of|at most|up to|no more than|höchstens|maximal|bis zu|nicht mehr als)"
        r"\s+(\d{1,5})\s+(?:wörter[n]?|worte[n]?|words?)\b", prompt, re.I)
    if explicit:
        return int(explicit[1])
    if re.search(r"\d+\s*(?:wörter[n]?|worte[n]?|words?|zeichen|characters?)\b", prompt, re.I):
        return 0
    return 130 if re.search(
        r"\b(?:(?:antworte|antworten sie|fasse? dich|erkläre|bitte) (?:bitte )?(?:kurz|knapp|prägnant)"
        r"|(?:kurze|knappe|prägnante) (?:antwort|zusammenfassung)|(?:answer|respond|explain) (?:briefly|concisely)"
        r"|(?:brief|concise) (?:answer|summary)|(?:keep it|be) (?:brief|concise))\b", prompt, re.I) else 0


def research_brief(prompt: str | None) -> str:
    # Guided prompts and corrections already carry the guidance, corrections with more text after it.
    if not prompt or "knowledge_read" not in prompt or _SCOPE in prompt:
        return ""
    limit = word_limit(prompt)
    explain = any(p.search(prompt) for p in (_WHY, _SCENARIO, _CONDITIONAL_QUESTION))
    if not limit and not explain:
        return ""
    parts = [_BRIEF, _brevity(limit) if limit else "", _INTERPRET if explain else "",
             _READING, _ATTRIBUTION, _SCOPE]
    return " ".join(filter(None, parts))


def guide_job(prompt: str) -> str:
    brief = research_brief(prompt)
    return f"{prompt}\n\n{brief}" if brief else prompt


def instructions(folder: Path, prompt: str, turn: str = "") -> None:
    flags = {
        "limit": word_limit(prompt),
        "why": bool(_WHY.search(prompt)),
        "consequence": bool(_SCENARIO.search(prompt)),
        "keys": bool(re.search(r"\bevidence[ -]?keys?\b|\bbelegschlüssel", prompt, re.I)),
        "read": "knowledge_read" in prompt,
        "private": bool(re.search(
            r"(?:ohne|keine) (?:persönliche[n]? daten|personenbezogene[n]? daten|personennamen|namen)"
            r"|(?:omit|without|no) (?:personal (?:data|names|information)|names)", prompt, re.I)),
    }
    # Added guidance and corrections are not part of the user's question. Without a turn the review
    # would use another salt and miss every anchor, so nothing is recorded.
    asked = prompt.partition(f"\n\n{_BRIEF}")[0]
    if turn and _SCOPE not in asked and (parts := request_parts(asked, turn)):
        flags["parts"] = parts
    if any(flags.values()):
        with contextlib.suppress(OSError):
            write_private_json(folder / f"quality-request-{turn}.json", flags, secret=True)
