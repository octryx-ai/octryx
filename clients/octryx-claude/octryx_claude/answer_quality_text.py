from __future__ import annotations

import hashlib
import re

from .answer_quality_patterns import _CONDITION, _GAP, _HEDGED, _INFERENCE, _MODAL, _WHETHER

_KEY = re.compile(r"(?<![\w-])[a-fA-F0-9]{32}:\d{1,10}(?!\w)")
_WORD = r"[^\W\d_]+(?:[-'’][^\W\d_]+)*"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def prose(answer: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\(https?://[^\s)]*\)", r"\1", answer)
    return _KEY.sub("", _bare_keys(re.sub(r"https?://\S+", "", text)))


def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+(?:[-’']\w+)*", text))


def _keys(items):
    return {k.lower() for k in items if isinstance(k, str) and _KEY.fullmatch(k)}


def _bare_keys(text: str) -> str:
    # Underscore emphasis touches the key and would otherwise hide it.
    return re.sub(r"(?<!\w)_{1,3}(?=[a-fA-F0-9]{32}:)|(?<=\d)_{1,3}(?!\w)", " ", text)


def _cited(text: str) -> set[str]:
    return _keys(_KEY.findall(_bare_keys(text)))


def _revisions(keys) -> set[str]:
    return {key.split(":")[0] for key in keys}


def _sentences(text: str) -> list[str]:
    # A short numeric date followed by a citation or a continuing clause keeps its source.
    text = re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(?=[ \t]+(?:[a-zäöü]|[(\[]))", r"\1/\2", text)
    # A German day followed by a month is part of the same attribution.
    text = re.sub(r"\b(\d{1,2})\.(?=\s+(?:Januar|Februar|März|April|Mai|Juni|Juli|August|"
                  r"September|Oktober|November|Dezember)\b)", r"\1", text, flags=re.I)
    return re.split(r"(?<=[.!?])\s+|[\n;]+", text)


def _clauses(sentence: str) -> list[str]:
    return re.split(r",\s+|\s+(?:and|but|while|whereas|und|aber|während|wohingegen)\s+", sentence, flags=re.I)


def _inferred_effect(text: str) -> bool:
    marker = _INFERENCE.search(text)
    return bool(marker and len(re.findall(_WORD, text[marker.end():])) >= 3 and not text.rstrip().endswith("?"))


def _conditional(text: str) -> bool:
    return bool(not text.rstrip().endswith("?") and _CONDITION.search(text) and _MODAL.search(text)
                and not _GAP.search(text) and not _WHETHER.search(text))


def _uncertain(text: str) -> bool:
    text = re.sub(r"(?<=[a-z,] )May\b", "", text)  # The month is not a hedge.
    return any(pattern.search(text) for pattern in (_GAP, _WHETHER, _HEDGED))
