"""Quote the stated problem, cause and decision from the description of a work item.

Every quote is an exact excerpt. A labelled section wins over causal wording in running text, and a kind that the
description does not state is left out. Headings, code, logs and text that may hold private data are never quoted.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import Any, NamedTuple

from .change_evidence import safe_subject

__all__ = ["MAX_QUOTE_CHARS", "extract_rationale"]

MAX_QUOTE_CHARS = 480
MAX_DESCRIPTION_CHARS = 32_000
MAX_PARAGRAPH_CHARS = 4_000

_LABELS = {
    "problem": "problem|problems|problem statement|problem description|issue|issue description|bug|symptom|symptoms"
    "|current behavior|current behaviour|actual behavior|actual behaviour|observed behavior|observed behaviour"
    "|problembeschreibung|problemstellung|fehler|fehlerbild|fehlerbeschreibung|symptome|aktuelles verhalten"
    "|tatsächliches verhalten",
    "cause": "cause|causes|root cause|root causes|root cause analysis|rca|reason|ursache|ursachen|grundursache"
    "|hauptursache|fehlerursache|ursachenanalyse|grund",
    "decision": "decision|solution|chosen solution|fix|resolution|approach|chosen approach|entscheidung|lösung"
    "|loesung|lösungsansatz|behebung|fehlerbehebung",
}
_KINDS = {label: kind for kind, labels in _LABELS.items() for label in labels.split("|")}

# Explicit wording only. A sentence that also hedges or negates is not a statement of the reason.
_STATED = {
    "problem": re.compile(
        r"\b(?:the (?:problem|issue) (?:is|was)(?! (?:fixed|resolved|closed))|das problem (?:ist|war|besteht|liegt))\b",
        re.IGNORECASE,
    ),
    "cause": re.compile(
        r"\b(?:caused by|(?:cause|reason) (?:is|was)"
        r"|verursacht durch|durch .{1,80}? verursacht|(?:ursache|grund) (?:dafür )?(?:ist|war)"
        r"|liegt daran, dass)\b",
        re.IGNORECASE,
    ),
    "decision": re.compile(
        r"\b(?:decided (?:to|against|on|that)|we (?:have )?(?:chose|chosen|agreed) (?:to|on)"
        r"|the (?:fix|solution|decision) (?:is|was) to"
        r"|(?:haben|wurde) .{0,80}?\b(?:entschieden|beschlossen)|wir entscheiden uns"
        r"|die (?:lösung|entscheidung) (?:ist|war))\b",
        re.IGNORECASE,
    ),
}
_UNCERTAIN = re.compile(
    r"\b(?:likely|seems?|suspect(?:ed)?|still investigating|under investigation|könnte|wird noch untersucht"
    r"|maybe|perhaps|possibly|probably|presumably|might|may be|could be|unclear|unknown|whether"
    r"|not (?:yet )?(?:been )?(?:because|due|caused|decided|agreed)|(?:is|was) not"
    r"|vielleicht|vermutlich|wahrscheinlich|möglicherweise|eventuell|unklar|unbekannt|ob"
    r"|nicht (?:weil|wegen|aufgrund|verursacht|entschieden|beschlossen)|(?:ist|war) (?:noch )?nicht)\b",
    re.IGNORECASE,
)
_PLACEHOLDER = re.compile(
    r"(?:tbd|tba|todo)\b.*|(?:to be|yet to be) (?:defined|determined|done|decided)|under investigation"
    r"|(?:is |still )?(?:not (?:yet )?(?:known|clear|available|decided)|unknown|unclear|open)"
    r"|(?:ist |noch )*(?:nicht bekannt|offen|unklar|unbekannt)",
    re.IGNORECASE,
)

_CODE = re.compile(
    r"(?<![\\{])\{(?P<macro>code|noformat)(?::[^}\n]*)?\}.*?(?:\{(?P=macro)\}|\Z)"
    r"|^[ \t]*(?:(?:>|[-+*]|\d+[.)])[ \t]*)*(?P<fence>`{3,}|~{3,})"
    r".*?(?:^[ \t]*(?:>[ \t]*)*(?P=fence)[`~]*[ \t]*\r?$|\Z)"
    r"|<pre\b.*?(?:</pre>|\Z)|<!--.*?(?:-->|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_NOT_PROSE = re.compile(
    r"\W{0,2}\d{4}-\d\d-\d\d[T ]\d\d:\d\d|\W{0,2}\d\d:\d\d:\d\d"  # log timestamps
    r"|\[?(?:TRACE|DEBUG|INFO|WARN|WARNING|ERROR|FATAL|SEVERE)\b\]?[:\s]"
    r"|Traceback \(|File \".*\", line \d|Caused by: |at [\w.$<>/]+\(|\.\.\. \d+ more"
    r"|(?:\w+\.)+\w*(?:Exception|Error)\b|\$ "
    r"|.*(?:\);|[^{]\{)$|[\]})]+[;,]?$"  # code
    r"|\||\{[^{}]*\}$|![^!]+!$|<[^>]*>$|https?://\S+$"  # tables, macros, images, template hints, links
)
_RULE = re.compile(r"[ \t]*(?:-{3,}|={3,}|\*{3,}|_{3,})")
_WIKI_HEADING = re.compile(r"^[ \t]*h[1-6]\.[ \t]+(.{1,200})", re.MULTILINE)
_MARKDOWN_HEADING = re.compile(r"[ \t]{0,3}#{1,6}[ \t]+(.{1,200})")
_BULLET = re.compile(r"[ \t]*(?:[-*#+•]+|\d+[.)])[ \t]+")

_LEAD = r"[ \t]*(?:[-*#+•]+[ \t]+)?(?:\d+[.)][ \t]+)?"
_NAME = r"(?P<name>[^\W\d_][\w&/ -]{0,40}?)[ \t]*"
_COLOR = r"(?:\{color[^}]*\})?"
_BOLD_LABEL = re.compile(
    rf"{_LEAD}{_COLOR}(?P<open>[*_]{{1,3}}){_COLOR}{_NAME}(?P<colon>:)?[ \t]*{_COLOR}(?P=open){_COLOR}[ \t]*"
    r"(?:[:–—-][ \t]*|(?=[A-ZÄÖÜ]|$)|(?(colon)|(?!)))"
)
_PLAIN_LABEL = re.compile(rf"{_LEAD}{_COLOR}[*_]{{0,3}}{_NAME}(?P<separator>:(?!//)|(?<=[ \t])[–—-](?=[ \t])|$)[ \t]*")
_OTHER_LABEL = re.compile(rf"{_LEAD}[*_]{{0,3}}[A-ZÄÖÜ][\w/-]*(?: [\w/-]+){{0,2}}[*_]{{0,3}}:[*_]{{0,3}}(?:\s|$)")
_BOLD_TITLE = re.compile(rf"[ \t]*{_COLOR}[*_]{{1,3}}[^\s*_][^*_]{{0,78}}(?<![.!?])[*_]{{1,3}}{_COLOR}:?")

_MARKUP = re.compile(r"\{[^}]*\}|\([^)]*\)")
_WORD = re.compile(r"[^\W\d_]{2,}")
# Not after single letters and common abbreviations, such as "e.g.", "z. B." and "bzw.".
_SENTENCE_BREAK = re.compile(
    r"(?<=[.!?])(?<!\b\w\.)(?<!\b(?:ca|vs|Nr|Dr)\.)(?<!\b(?:bzw|etc|inc)\.)(?P<close>[\"')*_]*)\s+"
    r"(?=[\"'(*_{\[]*[A-ZÄÖÜ0-9])"
    r"|\n(?=[ \t]*(?:[-*#+•]+|\d+[.)])[ \t])"
)
_PRIVATE_GERMAN = re.compile(r"(?:passwort|kennwort|zugangsdaten)\w*\s*(?:[:=]|(?:ist|lautet)\b)\s*\S", re.IGNORECASE)


class _Block(NamedTuple):
    kind: str | None
    start: int
    text: str


def extract_rationale(description: object, *, refuse: Callable[[str], bool]) -> list[dict[str, Any]]:
    """Return at most one quote each for problem, cause and decision, with the 1-based line where it starts.

    ``refuse`` says whether a text may hold a secret. A paragraph it refuses is withheld as a whole.
    """
    if not isinstance(description, str):
        return []
    text = description
    if len(text) > MAX_DESCRIPTION_CHARS:
        text = text[: text.rfind("\n", 0, MAX_DESCRIPTION_CHARS) + 1]
    blocks = [block for block in _blocks(text) if _is_safe(block.text, refuse)]
    rows = []
    for kind in _LABELS:
        labelled = (_section_quote(block) for block in blocks if block.kind == kind)
        stated = (_stated_quote(block, kind) for block in blocks if block.kind is None)
        found = next(filter(None, labelled), None) or next(filter(None, stated), None)
        if found:
            start, quote = found
            rows.append({"kind": kind, "quote": quote, "line": text.count("\n", 0, start) + 1})
    return rows


def _blocks(text: str) -> Iterator[_Block]:
    """Yield the paragraphs of prose, each with the kind of the section it belongs to."""
    masked = _CODE.sub(lambda match: re.sub(r"[^\n]", "\0", match[0]), text)
    wiki = _WIKI_HEADING.search(masked) is not None  # There "#" starts a numbered list, not a heading.
    kind: str | None = None
    under_heading = False  # A plain label covers one paragraph, a heading covers all up to the next one.
    span: tuple[int, int] | None = None
    offset = 0

    def close() -> Iterator[_Block]:
        nonlocal kind, span
        if span:
            yield _Block(kind, span[0], text[span[0] : span[1]])
            span = None
            if not under_heading:
                kind = None

    for raw in masked.split("\n"):
        begin, offset = offset, offset + len(raw) + 1
        line, code, _ = raw.partition("\0")
        line = line.rstrip()
        if code and not line.endswith((".", ":", "!", "?")):
            line = ""  # The code completes the sentence, so the rest alone would mislead.
        if not line:
            # A paragraph that ends with a colon continues after the blank line.
            if code or (not span and not under_heading) or (span and text[span[1] - 1] != ":"):
                yield from close()
                if not under_heading:
                    kind = None
            continue
        if heading := (
            _WIKI_HEADING
            if wiki or (kind and not under_heading and line.lstrip().startswith("# "))
            else _MARKDOWN_HEADING
        ).match(line):
            yield from close()
            kind, under_heading = _kind(heading[1]) or "other", True
            continue
        if _RULE.fullmatch(line):
            yield from close()
            continue
        label, labelled = _label(line, at_start=span is None)
        if labelled:
            yield from close()
            kind, under_heading = labelled, False
            begin, line = begin + label, line[label:]
        elif _BOLD_TITLE.fullmatch(line):
            yield from close()
            kind, under_heading = None, False
            continue
        elif not under_heading and (other := _OTHER_LABEL.match(line)):
            yield from close()
            kind = None
            if other.end() == len(line):
                continue
        prose = line.lstrip()
        if not prose or _NOT_PROSE.match(prose):
            if prose:
                yield from close()
                if not under_heading:
                    kind = None
            continue
        end = begin + len(line)
        span = (span[0] if span else end - len(prose), end)
        if code:
            yield from close()
    yield from close()


def _label(line: str, *, at_start: bool) -> tuple[int, str | None]:
    """Return the length and the kind of a known label at the start of the line."""
    if match := _BOLD_LABEL.match(line):
        return match.end(), _kind(match["name"])
    match = _PLAIN_LABEL.match(line)
    if not match or (not match["separator"] and not (at_start and match["name"][0].isupper())):
        return 0, None
    return match.end(), _kind(match["name"])


def _kind(title: str) -> str | None:
    """Return the kind a title names, or None when it names none or more than one."""
    words = " ".join(re.findall(r"[^\W\d_]+|[/&]", _MARKUP.sub(" ", title).partition(":")[0].casefold()))
    kinds = {_KINDS.get(part.strip()) for part in re.split(r"[/&]|\b(?:and|und)\b", words)} - {None}
    return kinds.pop() if len(kinds) == 1 else None


def _is_safe(text: str, refuse: Callable[[str], bool]) -> bool:
    if len(text) > MAX_PARAGRAPH_CHARS or _PRIVATE_GERMAN.search(text) or refuse(text):
        return False
    return safe_subject(_flat(text), refuse=refuse) is not None


def _section_quote(block: _Block) -> tuple[int, str] | None:
    start, text = block.start, block.text
    if block.kind in {"cause", "decision"} and (text.rstrip().endswith("?") or _UNCERTAIN.search(_flat(text))):
        return None
    if "\n" not in text and (bullet := _BULLET.match(text)):
        start, text = start + bullet.end(), text[bullet.end() :]
    if len(text) > MAX_QUOTE_CHARS:
        ends = [at + len(sentence) for at, sentence in _sentences(text)]
        cut = max((end for end in ends if end <= MAX_QUOTE_CHARS), default=0)
        text = text[: cut or max(text.rfind(" ", 0, MAX_QUOTE_CHARS + 1), 0)].rstrip()
    flat = _flat(_MARKUP.sub(" ", text)).strip("*_.!<>[] ")
    if len(_WORD.findall(text)) < 2 or _PLACEHOLDER.fullmatch(flat):
        return None
    return start, text


def _stated_quote(block: _Block, kind: str) -> tuple[int, str] | None:
    for at, sentence in _sentences(block.text):
        flat = _flat(sentence)
        if (
            len(sentence) <= MAX_QUOTE_CHARS
            and len(_WORD.findall(sentence)) >= 4
            and not flat.rstrip("*_\"')").endswith(("?", ":"))
            and _STATED[kind].search(flat)
            and not _UNCERTAIN.search(flat)
        ):
            return block.start + at, sentence
    return None


def _sentences(text: str) -> Iterator[tuple[int, str]]:
    """Yield each sentence or list item with its offset, without the list marker."""
    start = 0
    for match in [*_SENTENCE_BREAK.finditer(text), None]:
        end = len(text) if match is None else match.start() + len(match["close"] or "")
        bullet = _BULLET.match(text, start, end)
        begin = bullet.end() if bullet else start
        sentence = text[begin:end]
        begin += len(sentence) - len(sentence.lstrip())
        if sentence.strip():
            yield begin, sentence.strip()
        start = end if match is None else match.end()


def _flat(text: str) -> str:
    return " ".join(text.split())
