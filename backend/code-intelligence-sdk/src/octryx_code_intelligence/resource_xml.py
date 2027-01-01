"""File references in XML documents."""

from __future__ import annotations

from collections.abc import Iterator
from urllib.parse import unquote
from xml.parsers import expat

from .resource_paths import MAX_VALUE_CHARS
from .resource_rules import Reference, generic_reference
from .template_fields import ScanStopError

_XML_INCLUDES = frozenset("include import redefine override".split())
_XML_LOCATIONS = frozenset("href file resource schemalocation src project".split())


def xml_references(text: str) -> Iterator[Reference]:
    """Parse with expat. Internal entities are rejected and external ones are never loaded."""
    references: list[Reference] = []
    stack: list[tuple[str, int, list[str]]] = []
    # Input is already decoded, so any declared document encoding must be overridden.
    parser = expat.ParserCreate("utf-8")
    parser.buffer_text = True

    def add(reference: Reference | None) -> None:
        if reference:
            references.append(reference)

    def start(tag: str, attributes: dict[str, str]) -> None:
        line = parser.CurrentLineNumber
        element = tag.rpartition(":")[2].lower()
        stack.append((element, line, []))
        for attribute, value in attributes.items():
            for reference in _xml_attribute(element, attribute.rpartition(":")[2].lower(), value, line):
                add(reference)

    def characters(data: str) -> None:
        if stack and len(stack[-1][2]) <= MAX_VALUE_CHARS:
            stack[-1][2].append(data[: MAX_VALUE_CHARS + 1])

    def end(_tag: str) -> None:
        element, line, chunks = stack.pop()
        value = "".join(chunks).strip()
        parent = stack[-1][0] if stack else ""
        if (parent, element) == ("modules", "module"):
            add(Reference(value, line, "includes", explicit=True, manifests=("pom.xml",)))
        elif (parent, element) == ("parent", "relativepath"):
            add(Reference(value, line, "extends", explicit=True, manifests=("pom.xml",)))
        else:
            add(generic_reference(value, line))

    def doctype(_name: str, system_id: str | None, _public_id: str | None, _internal: int) -> None:
        if system_id:
            add(Reference(system_id, parser.CurrentLineNumber, "schema_ref"))

    def entity(
        _name: str, _parameter: int, value: str | None, _base: str | None, system_id: str | None, *_rest: object
    ) -> None:
        if value is not None:
            raise ScanStopError("internal XML entities are not supported")
        if system_id:
            add(Reference(system_id, parser.CurrentLineNumber, "includes", explicit=True))

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = characters
    parser.StartDoctypeDeclHandler = doctype
    parser.EntityDeclHandler = entity
    failure: ScanStopError | None = None
    try:
        parser.Parse(text.encode("utf-8", "replace"), True)
    except expat.ExpatError:
        failure = ScanStopError("malformed XML")
    except ScanStopError as stop:
        failure = stop
    yield from references
    if failure:
        raise failure


def _xml_attribute(element: str, attribute: str, value: str, line: int) -> Iterator[Reference | None]:
    if element in _XML_INCLUDES and attribute in _XML_LOCATIONS:
        if attribute in ("href", "schemalocation"):
            value = unquote(value.partition("#")[0])
        yield Reference(value, line, "includes", explicit=True)
    elif attribute == "schemalocation":
        # Whitespace-separated pairs of namespace and location.
        for location in value.split()[1::2]:
            yield Reference(unquote(location), line, "schema_ref")
    elif attribute == "nonamespaceschemalocation":
        yield Reference(unquote(value), line, "schema_ref", explicit=True)
    else:
        yield generic_reference(value, line)
