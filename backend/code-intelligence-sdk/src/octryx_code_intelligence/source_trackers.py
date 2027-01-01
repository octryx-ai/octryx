"""The rules by which each kind of tracker names its items.

A tracker decides alone whether a reference is one of its own and whether a stored record is that item.
Every piece of identity a record carries must agree; missing identity is never filled in by a guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import NamedTuple, Protocol

from .service_records import ServiceRecord
from .source_locations import SEGMENT, Repository, instance_location, normal_path, web_location

__all__ = ["BUILT_IN", "GITHUB", "KeyTracker", "NumberTracker", "SourceRecord", "SourceSystem", "Target"]

NUMBER = r"[1-9][0-9]{0,8}"
_BARE = re.compile(rf"#(?P<id>{NUMBER})")
_QUALIFIED = re.compile(rf"(?P<project>{SEGMENT}(?:/{SEGMENT})+)#(?P<id>{NUMBER})")
_PROJECT_KEY = re.compile(r"[A-Z][A-Z0-9_]{1,31}")
_ISSUE_KEY = rf"{_PROJECT_KEY.pattern}-{NUMBER}"

# Records of a configurable source. Their instance and project name a definition, so only a URL places them.
_GENERIC_TYPES = frozenset({"custom_rest"})
# A public host belongs to one tracker, although others use the same form of path.
PUBLIC_HOSTS = {
    "github.com": "github", "gitlab.com": "gitlab", "bitbucket.org": "bitbucket", "dev.azure.com": "azure_devops",
}  # fmt: skip


class SourceRecord(NamedTuple):
    """The stored identity of a work item. A value that is not known is empty."""

    key: str
    type: str
    instance: str = ""
    project_key: str = ""
    url: str = ""


class Target(NamedTuple):
    """The item a reference names. Authority and project are None when the reference leaves them open."""

    authority: str | None
    project: str | None
    id: str


class SourceSystem(Protocol):
    """What a host implements to add a tracker that ``KeyTracker`` and ``NumberTracker`` cannot describe."""

    @property
    def name(self) -> str: ...

    def lookup_keys(self, reference: str) -> tuple[str, ...]:
        """Return the keys under which the item may be stored, or nothing for a foreign reference."""
        ...

    def matches(self, reference: str, repository: Repository, record: SourceRecord) -> bool:
        """Whether ``record`` is certainly the item that ``reference`` names in ``repository``."""
        ...


@dataclass(frozen=True)
class KeyTracker:
    """A tracker whose keys are unique by themselves, such as ``APP-123``.

    ``issue_paths`` match URL paths. Group ``base`` is the path of the site; group ``id`` is the key and may be
    absent from a path that only a stored record uses.
    """

    name: str
    source_types: frozenset[str]
    key: re.Pattern[str]
    issue_paths: tuple[re.Pattern[str], ...] = ()

    def lookup_keys(self, reference: str) -> tuple[str, ...]:
        target = self._target(reference)
        return tuple(dict.fromkeys((reference, target.id))) if target else ()

    def matches(self, reference: str, repository: Repository, record: SourceRecord) -> bool:
        target = self._target(reference)
        native = record.type in self.source_types
        if target is None or not (native or record.type in _GENERIC_TYPES) or record.key not in (target.id, reference):
            return False
        stored = self._issue(record.url)
        if stored and stored.id not in ("", target.id):
            return False
        project, dash, _ = target.id.rpartition("-")
        if native and dash and _PROJECT_KEY.fullmatch(record.project_key) and record.project_key != project:
            return False
        if target.authority is None:
            return True
        # A URL names a site, so the record must be known to come from that site.
        if record.url and (stored is None or stored[:2] != target[:2]):
            return False
        site = instance_location(record.instance) if native else None
        if site and (site.authority != target.authority or site.path and normal_path(site.path) != target.project):
            return False
        return bool(stored or site)

    def _target(self, reference: str) -> Target | None:
        if self.key.fullmatch(reference):
            return Target(None, None, reference)
        issue = self._issue(reference)
        return issue if issue and issue.id else None

    def _issue(self, url: str) -> Target | None:
        location = web_location(url)
        for pattern in self.issue_paths if location else ():
            if match := pattern.fullmatch(location.path):
                return Target(location.authority, normal_path(match["base"]), match.groupdict().get("id") or "")
        return None


@dataclass(frozen=True)
class NumberTracker:
    """A tracker that numbers items within a project, so a number alone needs the repository it was found in.

    ``issue_path`` has the groups ``project`` and ``id``, ``remote_path`` the group ``project``. ``source_types``
    are also the accepted repository providers. ``prefix`` is a marker such as ``AB`` in ``AB#123``.
    """

    name: str
    source_types: frozenset[str]
    issue_path: re.Pattern[str]
    remote_path: re.Pattern[str]
    self_hosted: bool = True
    prefix: str = ""

    def lookup_keys(self, reference: str) -> tuple[str, ...]:
        if match := self._issue_match(reference):
            marked = f"{self.prefix or match['project'].strip('/')}#{match['id']}"
            keys = (reference, match["id"], f"#{match['id']}", marked)
        elif number := self._marked(reference) or self._number(reference):
            keys = (reference, number, f"#{number}")
        else:
            return ()
        return tuple(dict.fromkeys(keys))

    def target(self, reference: str, repository: Repository) -> Target | None:
        """Return the item, completed from the repository only when that repository belongs to this tracker."""
        if issue := self._issue(reference):
            return issue
        number = self._marked(reference)
        if number and repository.provider not in self.source_types:
            return Target(None, None, number)
        home = self._home(repository)
        if home is None:
            return None
        if number := number or self._number(reference, qualified=False):
            return Target(*home, number)
        match = None if self.prefix else _QUALIFIED.fullmatch(reference)
        return Target(home[0], normal_path(match["project"]), match["id"]) if match else None

    def matches(self, reference: str, repository: Repository, record: SourceRecord) -> bool:
        target = self.target(reference, repository)
        native = record.type in self.source_types
        if target is None or not (native or record.type in _GENERIC_TYPES) or not self._names(record.key, target):
            return False
        stored = self._issue(record.url)
        if record.url and (stored is None or stored.id != target.id or target.authority and stored != target):
            return False
        if not native:
            return stored is not None
        known = stored or target
        site = instance_location(record.instance)
        project = normal_path(record.project_key)
        if known.authority and known.project:
            if site and site.authority != known.authority:
                return False
            if site and site.path and not f"{known.project}/".startswith(f"{normal_path(site.path)}/"):
                return False
            if project and not f"/{known.project}".endswith(f"/{project}"):
                return False
        if stored or target.authority is None:
            return True
        # Without a URL the instance must name the host, and the key or project the whole project path.
        full = normal_path(f"{site.path}/{project}") if site and project else ""
        return site is not None and (target.project in (project, full) or "/" in record.key)

    def _names(self, key: str, target: Target) -> bool:
        if key in (target.id, f"#{target.id}") or self._marked(key) == target.id:
            return True
        if match := _QUALIFIED.fullmatch(key):
            return (normal_path(match["project"]), match["id"]) == target[1:]
        issue = self._issue(key)
        return issue is not None and issue == target

    def _marked(self, reference: str) -> str | None:
        marker = f"{self.prefix}#"
        number = reference.removeprefix(marker)
        return number if self.prefix and number != reference and re.fullmatch(NUMBER, number) else None

    def _number(self, reference: str, *, qualified: bool = True) -> str | None:
        match = _BARE.fullmatch(reference)
        if match is None and qualified and not self.prefix:
            match = _QUALIFIED.fullmatch(reference)
        return match["id"] if match else None

    def _home(self, repository: Repository) -> tuple[str, str] | None:
        location = repository.location
        if repository.provider not in self.source_types or location is None or not self._owns(location.authority):
            return None
        match = self.remote_path.fullmatch(location.path)
        return (location.authority, normal_path(match["project"])) if match else None

    def _issue_match(self, url: str) -> re.Match[str] | None:
        location = web_location(url)
        return self.issue_path.fullmatch(location.path) if location and self._owns(location.authority) else None

    def _issue(self, url: str) -> Target | None:
        location, match = web_location(url), self._issue_match(url)
        return Target(location.authority, normal_path(match["project"]), match["id"]) if location and match else None

    def _owns(self, authority: str) -> bool:
        owner = PUBLIC_HOSTS.get(authority)
        return owner == self.name or (owner is None and self.self_hosted)


_PAIR = rf"/(?P<project>{SEGMENT}/{SEGMENT})"
_NESTED = rf"/(?P<project>{SEGMENT}(?:/{SEGMENT})+)"
_BASE = rf"(?P<base>(?:/{SEGMENT})*)"

GITHUB = NumberTracker(
    "github", frozenset({"github"}), re.compile(rf"{_PAIR}/issues/(?P<id>{NUMBER})"), re.compile(_PAIR)
)
BUILT_IN: tuple[SourceSystem, ...] = (
    KeyTracker(
        "jira", frozenset({"jira"}), re.compile(_ISSUE_KEY),
        # A stored item may hold the API address, which names the site but not the key.
        (re.compile(rf"{_BASE}/browse/(?P<id>{_ISSUE_KEY})"),
         re.compile(rf"{_BASE}/rest/api/[a-z0-9]+/issue/[0-9]+")),
    ),
    KeyTracker("platform", frozenset({"platform"}), re.compile(_ISSUE_KEY)),
    ServiceRecord(),
    KeyTracker("servicenow", frozenset({"servicenow"}), re.compile(r"(?:INC|CHG|RITM|SCTASK|TASK|PRB)[0-9]{4,12}")),
    GITHUB,
    NumberTracker(
        "gitlab", frozenset({"gitlab"}), re.compile(rf"{_NESTED}/-/issues/(?P<id>{NUMBER})"), re.compile(_NESTED)
    ),
    # Only Bitbucket Cloud has issues. Its own links end with the title.
    NumberTracker(
        "bitbucket", frozenset({"bitbucket"}), re.compile(rf"{_PAIR}/issues/(?P<id>{NUMBER})(?:/{SEGMENT})?"),
        re.compile(_PAIR), self_hosted=False,
    ),
    NumberTracker(
        "azure_devops", frozenset({"azure_devops", "azure-devops"}),
        re.compile(rf"(?P<project>(?:/{SEGMENT})+)/_workitems/edit/(?P<id>{NUMBER})"),
        re.compile(rf"{_NESTED}/_git/{SEGMENT}"), prefix="AB",
    ),
)  # fmt: skip
