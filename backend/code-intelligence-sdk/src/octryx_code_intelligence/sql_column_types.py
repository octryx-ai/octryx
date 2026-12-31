"""Allowed literal type and option fragments for generated ADD COLUMN statements."""

import re

_FLAGS = re.IGNORECASE | re.ASCII
_SIZE = r"(?:\s*\(\s*\d{1,5}\s*(?:,\s*\d{1,5}\s*)?\))?"
_TYPE_NAME = (
    rf"(?:DOUBLE\s+PRECISION|(?:CHARACTER|BIT)\s+VARYING{_SIZE}"
    rf"|TIME(?:STAMP)?{_SIZE}\s+WITH(?:OUT)?\s+TIME\s+ZONE"
    rf"|[a-z_]\w*(?:\.[a-z_]\w*)?{_SIZE})(?:\[\])?"
)
_IDENT = r'(?:[a-z_]\w*|"[a-z_]\w*")'
_PART = rf"(?:{_IDENT}|CAST\s*\(\s*{_IDENT}\s+AS\s+TEXT\s*\)|'[-_ .:/]{{0,8}}')"
_CONCAT = rf"{_PART}(?:\s*\|\|\s*{_PART}){{1,16}}"
_SLICE = rf"(?:LEFT|RIGHT)\s*\(\s*{_IDENT}\s*,\s*\d{{1,5}}\s*\)"
_ENCODE = rf"ENCODE\s*\(\s*\(\s*{_IDENT}\s*\)::BYTEA\s*,\s*'(?:hex|base64|escape)'(?:::TEXT)?\s*\)"
_EXPR = rf"(?:{_IDENT}|{_SLICE}|{_CONCAT}|{_ENCODE})"
_STORED = rf"\s+GENERATED\s+ALWAYS\s+AS\s*\(\s*{_EXPR}\s*\)\s+STORED"
COLUMN_TYPE = re.compile(rf"\s*{_TYPE_NAME}(?:{_STORED})?\s*", _FLAGS)
_DEFAULT = (
    r"(?:[+-]?\d+(?:\.\d+)?|'[^'\\]*+(?:''[^'\\]*+)*+'|TRUE|FALSE|NULL"
    r"|CURRENT_(?:DATE|TIME|TIMESTAMP)|(?:NOW|GEN_RANDOM_UUID)\(\))"
    rf"(?:::{_TYPE_NAME})?"
)
COLUMN_OPTIONS = re.compile(rf"\s*(?:(?:NOT\s+NULL|NULL|UNIQUE|DEFAULT\s+{_DEFAULT})(?:\s+|\Z))*", _FLAGS)
