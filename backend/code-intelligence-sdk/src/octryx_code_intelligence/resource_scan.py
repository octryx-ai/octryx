"""Select the scanner for a resource file and yield its file references."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping

from .references import MENTION_SUFFIXES, Mention, mentions
from .resource_paths import file_name, is_local, join_path, parent_directory
from .resource_rules import Reference, classified_references
from .resource_scalars import MAX_DEPTH, ini_scalars, json_scalars, yaml_scalars
from .resource_xml import xml_references
from .template_fields import chart_files

_XML_SUFFIXES = frozenset("xml xsd xsl xslt wsdl pom config csproj vbproj fsproj props targets nuspec jrxml".split())
_INI_SUFFIXES = frozenset("ini cfg cnf conf properties env toml".split())
_REQUIREMENT_LINE = re.compile(r"(?:-r|-c|--requirement|--constraint)[ \t=]\s*(\S+)(?:\s+#.*)?$")
_REQUIREMENTS_NAME = re.compile(r"(?:requirements|constraints)[\w.-]*\.(?:txt|in)")
_SQL_TOKEN = re.compile(
    r"""
    ^[ \t]*(?P<command>@@?|(?:\\include_relative|\\include|\\ir|\\i|:r|\.read|source|start)[ \t]+)
    (?P<argument>'[^'\n]*'|"[^"\n]*"|[^\s;'"]++)[ \t]*+;?[ \t]*+\r?$
    |--[^\n]*
    |/\*(?:.*?\*/|.*)
    |'[^']*+(?:''[^']*+)*+'?
    |"[^"]*+"?
    |\$(?P<tag>(?:[A-Za-z_]\w*)?)\$(?:.*?\$(?P=tag)\$|.*)
    """,
    re.VERBOSE | re.MULTILINE | re.DOTALL | re.IGNORECASE,
)


def scan_references(source: str, text: str, index: Mapping[str, str]) -> Iterator[Reference]:
    name = file_name(source)
    suffix = name.rpartition(".")[2].lower() if "." in name else ""
    chart = chart_root(source, index)
    if chart is not None:
        for value, number in chart_files(text, MAX_DEPTH):
            yield Reference(value, number, explicit=True, base=chart)
    elif suffix in ("json", "jsonc"):
        yield from classified_references(source, json_scalars(text))
    elif suffix in ("yaml", "yml") or name == "Kustomization":
        yield from classified_references(source, yaml_scalars(text))
    elif suffix in _XML_SUFFIXES and (suffix != "config" or text.lstrip().startswith("<")):
        yield from xml_references(text)
    elif suffix == "sql":
        yield from _sql_references(text)
    elif suffix in _INI_SUFFIXES or suffix == "config" or name.startswith(".env"):
        yield from classified_references(source, ini_scalars(text, toml=suffix == "toml"))
    elif _REQUIREMENTS_NAME.fullmatch(name):
        for number, line in enumerate(text.split("\n"), 1):
            if match := _REQUIREMENT_LINE.match(line.strip()):
                yield Reference(match[1], number, "includes", explicit=True)
    elif name == ".gitattributes" or suffix in MENTION_SUFFIXES:
        for mention in mentions(name, suffix, text):
            if reference := _mentioned(source, mention, index):
                yield reference


def _mentioned(source: str, mention: Mention, index: Mapping[str, str]) -> Reference | None:
    args = (mention.value, mention.line, mention.relation)
    explicit = mention.relation == "includes"
    if mention.anchored:
        return Reference(*args, explicit=explicit, base=mention.base, inferred=mention.inferred)
    if not is_local(mention.value):
        return None
    # Scripts resolve paths from an unknown working directory: accept only an unambiguous file.
    value = mention.value.replace("\\", "/")
    found = {path for base in (parent_directory(source), "") if (path := join_path(base, value)) in index}
    if len(found) == 1:
        return Reference(found.pop(), mention.line, mention.relation, base="", inferred=mention.inferred)
    return None if found else Reference(*args, explicit=explicit)


def chart_root(source: str, index: Mapping[str, str]) -> str | None:
    directory = parent_directory(source)
    while directory:
        parent = parent_directory(directory)
        if file_name(directory) == "templates" and (f"{parent}/Chart.yaml" if parent else "Chart.yaml") in index:
            return parent
        directory = parent
    return None


def _sql_references(text: str) -> Iterator[Reference]:
    line, position = 1, 0
    for match in _SQL_TOKEN.finditer(text):
        if match["command"] is None:
            continue
        line += text.count("\n", position, match.start("command"))
        position = match.start("command")
        command = match["command"].strip().lower()
        yield Reference(
            match["argument"].strip("\"'"),
            line,
            "includes",
            explicit=command.startswith("\\"),
            root_fallback=command not in ("\\ir", "\\include_relative", "@@"),
        )
