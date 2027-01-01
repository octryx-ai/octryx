from __future__ import annotations

import re

from .answer_quality_patterns import (
    _ADVICE,
    _CAUSAL,
    _CONDITION,
    _CONTRAST,
    _DURATION,
    _FIGURE,
    _GAP,
    _REASONED,
    _ROLLED,
    _SEARCHED,
    _SOURCE,
    _STATUS,
    _VALUE,
)
from .answer_quality_text import _KEY, _WORD, _bare_keys, _conditional, _inferred_effect, _sentences, _uncertain

_REF = "\ufffc"  # Stands for one resolved evidence reference while Markdown is reduced to plain claims
_FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})")
_ITEM = re.compile(r"[ \t]*(?:[-*+]|\d{1,3}[.)])[ \t]+")
_HEAD = re.compile(r"[ \t]{0,3}#{1,6}(?:[ \t]+|$)")
_NOTE = re.compile(r"^[ \t]{0,3}\[(\^?[^\]\n]{1,64})\]:[ \t]*([^\n]*)$", re.M)
_CITATION = r"(?:evidence|sources?|keys?|references?|citations?|see|belege?|belegschlüssel|quellen?|nachweise?|siehe)"
_LABEL = re.compile(rf"\W*{_CITATION}\b[^.!?:\n]{{0,20}}:", re.I)


def _resolve_references(answer: str) -> str:
    text = _bare_keys(answer.replace(_REF, "").replace("\r\n", "\n"))
    notes = {m[1].casefold(): bool(_KEY.search(m[2])) for m in _NOTE.finditer(text) if not _KEY.search(m[1])}
    text = _NOTE.sub(lambda m: m[0] if _KEY.search(m[1]) else "", text)

    def link(match) -> str:
        label = _KEY.sub("", match[1])
        return f"{label} {_REF}" if _KEY.search(match[0]) else label

    text = re.sub(r"\[([^\]\n]{0,300})\]\(([^)\n]{0,2000})\)", link, text)
    text = re.sub(r"\[([^\]\n]{0,300})\]\[([^\]\n]{1,64})\]",
                  lambda m: f"{m[1]} {_REF}" if notes.get(m[2].casefold()) else m[0], text)
    text = re.sub(r"\[(\^?[^\]\n]{1,64})\]", lambda m: _REF if notes.get(m[1].casefold()) else m[0], text)
    text = _KEY.sub(_REF, text)
    return re.sub(r"https?://\S+", lambda m: _REF if _REF in m[0] else "", text)


def _blocks(answer: str) -> list[tuple[str, str]]:
    blocks: list[list[str]] = []
    fence, joined, table = "", False, False
    for raw in _resolve_references(answer).split("\n"):
        line = re.sub(r"^(?:[ \t]{0,3}>[ \t]?)+", "", raw)
        if mark := _FENCE.match(line):
            if not fence or fence == mark[1][0]:
                fence = "" if fence else mark[1][0]
            joined = False
        elif fence:
            if _REF in line:
                blocks.append(["text", _REF])
        elif not line.strip():
            joined = table = False
        elif "-" in line and not line.strip(" \t|:-"):
            if table := "|" in line:
                if blocks:
                    blocks[-1][0] = "columns"
            joined = False
        elif not line.strip(" \t*_="):
            joined = False
        elif head := _HEAD.match(line):
            blocks.append(["head", line[head.end():]])
            joined = table = False
        elif line.lstrip().startswith("|") or (table and "|" in line):
            blocks.append(["row", line.replace("|", " ")])
            joined = False
        elif item := _ITEM.match(line):
            blocks.append(["item", line[item.end():]])
            joined, table = True, False
        elif joined:
            blocks[-1][1] += " " + line.strip()
        else:
            blocks.append(["text", line.strip()])
            joined, table = True, False
    # Emphasis and code marks carry no meaning here. Underscores inside identifiers stay.
    return [(kind, re.sub(r"[*`]+|(?<!\w)_+|_+(?!\w)", "", text)) for kind, text in blocks]


def _consequential(sentence: str, words: int = 3) -> bool:
    text = sentence.replace(_REF, " ").strip()
    if text.endswith("?"):
        return False
    if _conditional(text) or _inferred_effect(text):
        return True
    return any(len(re.findall(r"[^\W\d_]{2,}", part)) >= words and not _uncertain(part) and not _ADVICE.search(part)
               and any(p.search(part) for p in (_STATUS, _ROLLED, _CAUSAL, _REASONED, _FIGURE, _VALUE, _DURATION))
               for part in _CONTRAST.split(text))


def _only_references(block: tuple[str, str]) -> bool:
    kind, text = block
    if kind == "head" or _REF not in text:
        return False
    return bool(_LABEL.match(text)) or not re.search(
        r"[^\W\d_]{2,}", re.sub(rf"\b{_CITATION}\b", "", text, flags=re.I))


def _supported(blocks: list[tuple[str, str]], index: int) -> bool:
    # Support comes from a reference line directly after a block, or a cited heading or lead-in directly before it.
    kind, text = blocks[index]
    first = last = index
    if kind in {"item", "row"}:
        while first and blocks[first - 1][0] == kind:
            first -= 1
        while last + 1 < len(blocks) and blocks[last + 1][0] == kind:
            last += 1
        if kind == "row" and first and blocks[first - 1][0] == "columns":
            first -= 1
    if any(_only_references(blocks[i]) for i in (index + 1, last + 1) if i < len(blocks)):
        return True
    if text.rstrip().endswith(":") and index + 1 < len(blocks) and _REF in blocks[index + 1][1]:
        return True
    if not first:
        return False
    before_kind, before = blocks[first - 1]
    return _REF in before and (before_kind == "head" or (kind != "text" and before.rstrip(f" {_REF}").endswith(":")))


def _uncited_location(answer: str, *, keys_required: bool) -> tuple[int, int] | None:
    blocks = _blocks(answer)
    for index, (kind, text) in enumerate(blocks):
        if kind in {"head", "columns"}:
            continue
        parts = _sentences(text)
        for n, part in enumerate(parts):
            if not _consequential(part, 1 if kind == "row" else 3):
                continue
            # A key commonly follows the claim, or covers the sentence that continues it.
            if any(_REF in near for near in parts[max(0, n - 1):n + 3]):
                continue
            if not keys_required and _SOURCE.search(part):
                continue
            if not _supported(blocks, index):
                return index + 1, n + 1
    return None


def _reports_only_gaps(answer: str) -> bool:
    parts = [part for kind, text in _blocks(answer) if kind not in {"head", "columns"}
             for part in _sentences(text) if re.search(_WORD, part)]
    return any(_GAP.search(part) for part in parts) and all(
        (_GAP.search(part) or _SEARCHED.search(part)) and not _consequential(part) for part in parts)


def _unattributed_status(line: str) -> bool:
    match = _STATUS.search(line)
    if match and _CONDITION.search(line[:match.start()]) and _conditional(line):
        return False
    return bool(match and not _SOURCE.search(line) and not line.rstrip().endswith("?")
                and not _uncertain(line[:match.end()]))
