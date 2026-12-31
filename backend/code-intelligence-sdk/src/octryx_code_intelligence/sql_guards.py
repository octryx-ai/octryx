"""Recognize explicit and catalog-based absence checks on PostgreSQL CREATE TABLE."""

from __future__ import annotations

import re
from collections import Counter
from itertools import islice

from .sql_do_blocks import read_do_block
from .sql_execute import read_execute
from .sql_tokens import (
    PLPGSQL_TOKEN,
    Lines,
    Token,
    dialect_patterns,
    is_symbol,
    read_identifier,
    read_statement,
    skip_words,
    word_at,
)  # fmt: skip

MAX_BLOCK_TOKENS = 50_000
MAX_NESTING = 32
MAX_CONDITION_NESTING = 4
_MAX_STORED_NAME = 63  # PostgreSQL cuts longer names.

# PostgreSQL nests comments, but the tokenizers end them at the first terminator.
_NESTED_COMMENT = re.compile(r"/\*(?:(?!\*/).)*?/\*", re.DOTALL)
_LITERAL = re.compile(r"'([^'\\]+)'")
_LOOKUP = ["SELECT", "FROM", "INFORMATION_SCHEMA", ".", "TABLES", "WHERE"]
_FILTERS = frozenset(("TABLE_NAME", "TABLE_SCHEMA", "TABLE_TYPE"))
# In a lookup, such a name is a column or ambiguous, but never clearly a variable.
_COLUMNS = _FILTERS | frozenset(
    "TABLE_CATALOG SELF_REFERENCING_COLUMN_NAME REFERENCE_GENERATION USER_DEFINED_TYPE_CATALOG "
    "USER_DEFINED_TYPE_SCHEMA USER_DEFINED_TYPE_NAME IS_INSERTABLE_INTO IS_TYPED COMMIT_ACTION".split()
)

_Table = tuple[str | None, str]
# Tables that are absent when a branch starts, with the variables that the proof depends on.
_Absent = dict[_Table, frozenset[str]]


def guarded_creates(text: str, *, on_limit=None) -> set[int]:
    """Return guarded CREATE TABLE lines, excluding lines shared with unguarded statements."""
    scan, token = dialect_patterns(text)
    lines = Lines(text)
    found: dict[bool, set[int]] = {True: set(), False: set()}
    position = 0
    while match := scan.search(text, position):
        position = match.end()
        if match[0].startswith("/*") and _NESTED_COMMENT.search(match[0]):
            return set()
        if match.lastgroup == "ddl":
            tokens, position = read_statement(token, text, match.start())
            if _creates_table(tokens):
                found[_has_explicit_guard(tokens)].add(lines.at(match.start()))
        elif match.lastgroup == "do" and (block := read_do_block(text, position)):
            if _NESTED_COMMENT.search(text, position, block.end):
                continue
            proven = _BlockGuards(_block_tokens(text, position, block.end, on_limit)).proven()
            position = block.end
            for statement in block.statements:
                first, source, start = lines.at(statement.start), text, statement.start
                if statement.kind == "string":
                    source, start = read_execute(statement) or "", 0
                tokens, _ = read_statement(PLPGSQL_TOKEN, source, start)
                if _creates_table(tokens):
                    first += source.count("\n", start, tokens[0].start)
                    found[statement.start in proven or _has_explicit_guard(tokens)].add(first)
    return found[True] - found[False]


def _creates_table(tokens: list[Token]) -> bool:
    """Accept every CREATE with the word TABLE, because an unclear statement may only remove a line."""
    return word_at(tokens, 0) == "CREATE" and any(word_at(tokens, index) == "TABLE" for index in range(len(tokens)))


def _has_explicit_guard(tokens: list[Token]) -> bool:
    # A temporary table has its own schema, so modifiers are not accepted.
    named = len(tokens) > 5 and read_identifier(tokens[5]) is not None
    return named and skip_words(tokens, 1, "TABLE", "IF", "NOT", "EXISTS") == 5


def _block_tokens(text: str, position: int, end: int, on_limit=None) -> list[Token]:
    """Return the tokens of the dollar-quoted body of a readable block, or none if there are too many."""
    matches = PLPGSQL_TOKEN.finditer(text, position, end)
    body = next((match for match in matches if match.lastgroup == "string" and match[0].startswith("$")), None)
    if body is None:
        return []
    start = text.index("$", body.start() + 1) + 1
    matches = PLPGSQL_TOKEN.finditer(text, start, body.end() - (start - body.start()))
    kept = (match for match in matches if match.lastgroup != "skip")
    tokens = [Token(m.lastgroup or "other", m[0], m.start(), m.end()) for m in islice(kept, MAX_BLOCK_TOKENS + 1)]
    if len(tokens) > MAX_BLOCK_TOKENS and on_limit:
        on_limit()
    return tokens if len(tokens) <= MAX_BLOCK_TOKENS else []


def _stored_name(tokens: list[Token], index: int) -> str | None:
    """Return one name part as PostgreSQL stores it, if that does not depend on the server."""
    if index >= len(tokens) or read_identifier(tokens[index]) is None:
        return None
    text = tokens[index].text
    if not text.isascii():
        return None
    if tokens[index].kind == "word":
        name = text.lower()
    elif text.startswith('"'):
        name = text[1:-1].replace('""', '"')
    else:
        return None
    return name if len(name) <= _MAX_STORED_NAME else None


def _created_table(tokens: list[Token]) -> _Table | None:
    qualified = is_symbol(tokens, 3, ".")
    schema, name = _stored_name(tokens, 2), _stored_name(tokens, 4 if qualified else 2)
    plain = word_at(tokens, 1) == "TABLE" and is_symbol(tokens, 5 if qualified else 3, "(")
    if schema is None or name is None or not plain:
        return None
    return (schema if qualified else None), name


class _BlockGuards:
    """Follow one block in order. The first statement that is not understood ends the search.

    A variable counts only if each of its uses is a declaration, a lookup or a plain read. Any other use,
    such as an assignment, may change it.
    """

    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._literals: dict[str, str] = {}
        self._flags: set[str] = set()
        self._lookups: dict[str, tuple[_Table, frozenset[str]]] = {}
        self._understood: Counter[str] = Counter()
        self._creates: dict[int, frozenset[str]] = {}

    def proven(self) -> set[int]:
        """Return the offsets of the guarded CREATE keywords."""
        self._follow(self._declarations())
        names = (read_identifier(token) for token in self._tokens)
        uses = Counter(name.key for name in names if name)
        clear = {key for key, count in uses.items() if count == self._understood[key]}
        return {start for start, variables in self._creates.items() if variables <= clear}

    def _note(self, tokens: list[Token]) -> None:
        self._understood.update(token.text.casefold() for token in tokens if token.kind == "word")

    def _until(self, index: int, stop: str) -> int | None:
        """Find the word or semicolon that ends a statement head; CASE expressions have their own THEN."""
        for position in range(index, len(self._tokens)):
            word = word_at(self._tokens, position) or self._tokens[position].text
            if word == stop:
                return position
            if word == ";" or (word == "CASE" and stop != ";"):
                return None
        return None

    def _declarations(self) -> int:
        """Read the declarations and return the index of BEGIN."""
        index = skip_words(self._tokens, 0, "DECLARE")
        while index and word_at(self._tokens, index) != "BEGIN":
            end = self._until(index, ";")
            if end is None:
                return len(self._tokens)
            self._declare(self._tokens[index:end])
            index = end + 1
        return index

    def _declare(self, item: list[Token]) -> None:
        if len(item) < 2 or item[0].kind != "word":
            return
        key = item[0].text.casefold()
        if key in self._literals or key in self._flags or key.upper() in _COLUMNS:
            return
        index = skip_words(item, 1, "CONSTANT")
        operator = "".join(token.text.upper() for token in item[index + 1 : -1])
        literal = _LITERAL.fullmatch(item[-1].text)
        if word_at(item, index) in ("BOOLEAN", "BOOL"):
            self._flags.add(key)
        elif word_at(item, index) in ("TEXT", "VARCHAR", "NAME") and operator in (":=", "=", "DEFAULT") and literal:
            self._literals[key] = literal[1]
        else:
            return
        self._note(item[:1])

    def _follow(self, index: int) -> None:
        tokens = self._tokens
        if word_at(tokens, index) != "BEGIN":
            return
        branches: list[_Absent] = [{}]
        index += 1
        while branches and len(branches) <= MAX_NESTING and index < len(tokens):
            word = word_at(tokens, index)
            end: int | None = index
            if word in ("IF", "ELSIF", "ELSEIF"):
                end = self._until(index + 1, "THEN")
                condition = tokens[index + 1 : end]
                if word != "IF":
                    branches.pop()
                branches.append(self._absent(condition))
                self._note(condition)
            elif word == "ELSE":
                branches[-1] = {}
            elif word in ("BEGIN", "LOOP"):
                branches.append({})
            elif word in ("FOR", "FOREACH", "WHILE"):
                end = self._until(index + 1, "LOOP")
                branches.append({})
            elif word in ("CASE", "WHEN", "EXCEPTION"):
                return  # A handler may run before the lookup has finished.
            elif is_symbol(tokens, index, "<"):
                end = index + 4  # <<label>>
            elif word != "DECLARE":
                end = self._until(index, ";")
                if word == "END":
                    branches.pop()
                else:
                    self._statement(tokens[index:end], branches)
            if end is None:
                return
            index = end + 1

    def _statement(self, statement: list[Token], branches: list[_Absent]) -> None:
        start = statement[0].start if statement else -1
        if len(statement) == 2 and word_at(statement, 0) == "EXECUTE" and (sql := read_execute(statement[1])):
            start = statement[1].start
            statement, _ = read_statement(PLPGSQL_TOKEN, sql, 0)
        word = word_at(statement, 0)
        if word == "RAISE":
            self._note(statement)
        elif word == "SELECT" and len(branches) == 1:  # A lookup in a branch or loop may not run.
            self._assign_lookup(statement)
        elif word == "CREATE" and (table := _created_table(statement)):
            for absent in branches:
                for key in (table, (None, table[1])):
                    if key in absent:
                        self._creates[start] = absent[key]

    def _assign_lookup(self, statement: list[Token]) -> None:
        """Read ``SELECT EXISTS (lookup) INTO flag``. A second lookup would reassign the flag."""
        words = [token.text.upper() for token in statement]
        if words[:3] != ["SELECT", "EXISTS", "("] or words[-3:-1] != [")", "INTO"]:
            return
        flag = statement[-1].text.casefold()
        lookup = self._lookup(statement[3:-3])
        if lookup and flag in self._flags and flag not in self._lookups:
            self._lookups[flag] = lookup
            self._note(statement)

    def _lookup(self, query: list[Token]) -> tuple[_Table, frozenset[str]] | None:
        """Read ``SELECT 1 FROM information_schema.tables WHERE column = value [AND ...]``."""
        head = [token.text.upper() for token in query[:7]]
        filters = query[7:]
        if head[:1] + head[2:] != _LOOKUP or head[1] not in ("1", "*", "TRUE") or len(filters) % 4 != 3:
            return None
        values: dict[str, str] = {}
        variables: set[str] = set()
        for index in range(0, len(filters), 4):
            column, key = word_at(filters, index), filters[index + 2].text.casefold()
            literal = _LITERAL.fullmatch(filters[index + 2].text)
            value = literal[1] if literal else self._literals.get(key)
            joined = index == 0 or word_at(filters, index - 1) == "AND"
            if column not in _FILTERS or column in values or not is_symbol(filters, index + 1, "="):
                return None
            if value is None or not joined:
                return None
            values[column] = value
            if literal is None:
                variables.add(key)
        if "TABLE_NAME" not in values or values.get("TABLE_TYPE", "BASE TABLE") != "BASE TABLE":
            return None
        return (values.get("TABLE_SCHEMA"), values["TABLE_NAME"]), frozenset(variables)

    def _absent(self, condition: list[Token], nesting: int = 0) -> _Absent:
        """Return the tables that are absent if ``condition`` is true; only terms joined by AND count."""
        terms: list[list[Token]] = [[]]
        depth = 0
        for index, token in enumerate(condition):
            depth += is_symbol(condition, index, "(") - is_symbol(condition, index, ")")
            word = word_at(condition, index) if depth == 0 else ""
            if depth < 0 or word in ("OR", "BETWEEN"):
                return {}
            if word == "AND":
                terms.append([])
            else:
                terms[-1].append(token)
        absent: _Absent = {}
        for term in terms:
            words = [token.text.upper() for token in term]
            if len(term) == 2 and words[0] == "NOT" and (flag := term[1].text.casefold()) in self._lookups:
                table, variables = self._lookups[flag]
                absent[table] = variables | {flag}
            elif words[:3] == ["NOT", "EXISTS", "("] and words[-1] == ")" and (found := self._lookup(term[3:-1])):
                absent[found[0]] = found[1]
            elif words[:1] == ["("] and words[-1] == ")" and nesting < MAX_CONDITION_NESTING:
                absent.update(self._absent(term[1:-1], nesting + 1))
        return absent
