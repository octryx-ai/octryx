"""Ship the generic phased workflows: created once, updated only while nobody changed them."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.compatibility.work import neutral_seed_wording

from ...models import FlowDefinition, FlowDefinitionVersion, User
from ..flow_seed_contract import SEED_MARKER, definition_digest
from ..workflow_runs.canvas_layout import LAYOUT_KEY, layout_positions, with_layout
from ..workflow_runs.fragments.compiler import compile_composite, composition_settings
from ..workflow_runs.fragments.format import FragmentError, ResolvedFragment, fragment_refs, parse_fragment
from ..workflow_runs.graph import parse_phased_definition
from ..workflow_runs.handoff.contract import canonical_hash
from ..workflow_runs.seed_bindings import bound_templates
from .crud import create_flow_definition, next_flow_version_number
from .publishing import publish_flow_definition_version
from .seed_availability import fit_definition, installed_seeds
from .validation import validate_flow_definition

logger = logging.getLogger(__name__)
# The seed data stays with the graph format it is written in.
_SEEDS_DIR = Path(__file__).resolve().parents[1] / "workflow_runs" / "seeds"
SEEDS_PATH = _SEEDS_DIR / "phased_workflows.json"
FRAGMENT_SEEDS_PATH = _SEEDS_DIR / "phased_fragments.json"
FRAGMENT_SEED_MARKER = "phased_fragments"
FITTED_KEY = "seed_fitted"  # a version seeded without the optional steps of absent providers

# Which shipped workflows a fresh installation has active: ``availability`` per seed, "default"
# (active) or "optional" (shipped inactive; an admin switches it on). An existing flow keeps its own switch.
AVAILABILITY_OPTIONAL = "optional"


def phased_fragment_seeds() -> list[dict[str, Any]]:
    return json.loads(FRAGMENT_SEEDS_PATH.read_text(encoding="utf-8"))


def _seed_composition(seed: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    source = seed["definition_source"]
    shipped = {(item["key"], canonical_hash(item["definition"])): item for item in phased_fragment_seeds()}
    resolved = {}
    for ref in fragment_refs(source):
        fragment = shipped.get((ref.fragment_key, ref.checksum))
        if fragment is None:
            raise FragmentError([{"code": "fragment_pin_unresolved", "message": (
                f"Seed {seed['key']}: no shipped fragment {ref.fragment_key} with checksum {ref.checksum}.")}])
        resolved[ref.node_id] = ResolvedFragment(
            key=ref.fragment_key, version_id="", version=1, checksum=ref.checksum,
            definition=parse_fragment(fragment["definition"]))
    composition = compile_composite(source, resolved)
    return composition.definition, composition_settings(composition, source)


def phased_seeds() -> list[dict[str, Any]]:
    templates = json.loads(SEEDS_PATH.read_text(encoding="utf-8"))
    return [compiled_seed(seed) for seed in bound_templates(templates)]


def compiled_seed(seed: dict[str, Any]) -> dict[str, Any]:
    return {**seed, "definition": _seed_composition(seed)[0]} if "definition_source" in seed else seed


async def _pinned_composition(db: AsyncSession, seed: dict[str, Any]) -> dict[str, Any] | None:
    # Never written onto an existing version.
    if "definition_source" not in seed:
        return None
    _definition, composition = _seed_composition(seed)
    pins: dict[tuple[str, str], tuple[str, int]] = {}
    for item in composition.get("fragments") or []:
        rows = (await db.execute(select(FlowDefinitionVersion).join(
            FlowDefinition, FlowDefinition.id == FlowDefinitionVersion.flow_id).where(
            FlowDefinition.key == item["key"], FlowDefinition.project_id.is_(None),
            FlowDefinitionVersion.status == "published"))).scalars().all()
        match = next((row for row in rows if canonical_hash(row.definition_json or {}) == item["checksum"]), None)
        if match is not None:
            pins[(item["key"], item["checksum"])] = (match.id, match.version)
    for entry in [*(composition.get("fragments") or []), *dict(composition.get("provenance") or {}).values()]:
        pin = pins.get((entry.get("key"), entry.get("checksum")))
        if pin is not None:
            entry["version_id"], entry["version"] = pin
    return composition


async def _seed_settings(db: AsyncSession, seed: dict[str, Any], digest: str, marker: str) -> dict[str, Any]:
    composition = await _pinned_composition(db, seed)
    return {"seed": marker, "seed_digest": digest, **({"composition": composition} if composition else {}),
            **({FITTED_KEY: True} if seed.get("fitted") else {})}


async def _keeps_stored_version(db: AsyncSession, flow: FlowDefinition, seed: dict[str, Any] | None) -> bool:
    # A provider that was removed never rewrites a stored workflow: only a version that was itself fitted to a
    # smaller installation follows the fitted seed.
    if seed is None:
        return True
    if not seed.get("fitted"):
        return False
    current = await db.get(FlowDefinitionVersion, flow.current_version_id or "")
    return current is None or not dict(current.runtime_settings or {}).get(FITTED_KEY)


def _fragment_keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        own = {str(node["fragment_key"])} if node.get("fragment_key") else set()
        return own.union(*(_fragment_keys(value) for value in node.values()))
    if isinstance(node, list):
        return set().union(*(_fragment_keys(value) for value in node))
    return set()


def _used_fragments() -> set[str]:
    return _fragment_keys(list(installed_seeds(phased_seeds()).values()))


async def seed_phased_fragments(db: AsyncSession, *, admin_user: User) -> dict[str, int]:
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    used = _used_fragments()
    for seed in phased_fragment_seeds():
        digest = definition_digest(seed["definition"])
        existing = (await db.execute(select(FlowDefinition).where(
            FlowDefinition.key == seed["key"], FlowDefinition.project_id.is_(None)))).scalars().first()
        fitted, missing = fit_definition(seed["definition"])
        runnable = not missing and fitted == seed["definition"]
        if existing is None and (seed["key"] not in used or not runnable):
            continue  # no workflow of this installation uses it: a fresh one is not shown a part nobody runs
        if existing is not None and not runnable:
            counts["unchanged"] += 1  # its provider is absent: the stored fragment stays as it is
            continue
        if existing is not None:
            updated = await _update_seed(db, existing, seed, digest, admin_user, marker=FRAGMENT_SEED_MARKER,
                                         publish_metadata={})
            counts["updated" if updated else "unchanged"] += 1
            continue
        created = await create_flow_definition(db, current_user=admin_user, payload={
            "key": seed["key"], "name": seed["name"], "description": seed["description"],
            "definition": seed["definition"],
            "runtime_settings": {"seed": FRAGMENT_SEED_MARKER, "seed_digest": digest},
        })
        await publish_flow_definition_version(db, version_id=created["versions"][0]["id"], current_user=admin_user,
                                              publish_metadata={}, shipped=True)
        counts["created"] += 1
        logger.info("Seeded phased fragment: key=%s", seed["key"])
    await db.flush()
    return counts


async def seed_phased_workflows(db: AsyncSession, *, admin_user: User) -> dict[str, int]:
    fragments = await seed_phased_fragments(db, admin_user=admin_user)
    counts: dict[str, Any] = {"created": 0, "updated": 0, "unchanged": 0}
    shipped = phased_seeds()
    offered = installed_seeds(shipped)
    for key in [seed["key"] for seed in shipped]:
        seed = offered.get(key)
        existing = (await db.execute(select(FlowDefinition).where(
            FlowDefinition.key == key, FlowDefinition.project_id.is_(None)))).scalars().first()
        if existing is not None and await _keeps_stored_version(db, existing, seed):
            counts["unchanged"] += 1
            continue
        if seed is None:
            continue
        digest = definition_digest(seed["definition"])
        if existing is not None:
            # A switched-off optional workflow still gets the shipped content (publishing needs it on for a moment).
            off = not existing.is_active and seed.get("availability") == AVAILABILITY_OPTIONAL \
                and existing.status != "archived"
            existing.is_active = existing.is_active or off
            try:
                updated = await _update_seed(db, existing, seed, digest, admin_user)
            finally:
                if off:
                    existing.is_active = False
            counts["updated" if updated else "unchanged"] += 1
            continue
        created = await create_flow_definition(db, current_user=admin_user, payload={
            "key": seed["key"], "name": seed["name"], "description": seed["description"],
            "definition": seed["definition"], "runtime_settings": await _seed_settings(db, seed, digest, SEED_MARKER),
        })
        await publish_flow_definition_version(db, version_id=created["versions"][0]["id"], current_user=admin_user,
                                              shipped=True)  # shipped content: exempt from four-eyes
        if seed.get("availability") == AVAILABILITY_OPTIONAL:
            flow = await db.get(FlowDefinition, created["id"])
            if flow is not None:
                flow.is_active = False
        counts["created"] += 1
        logger.info("Seeded phased workflow: key=%s", seed["key"])
    await db.flush()
    counts["fragments"] = fragments
    return counts


async def _update_seed(db: AsyncSession, flow: FlowDefinition, seed: dict[str, Any], digest: str,
                       admin_user: User, *, marker: str = SEED_MARKER,
                       publish_metadata: dict[str, Any] | None = None) -> bool:
    if flow.status == "archived" or (not flow.is_active and seed.get("availability") != AVAILABILITY_OPTIONAL):
        # An admin archived it: never revived, and never a publish that would refuse and abort the bootstrap.
        logger.info("Changed phased seed not applied: the workflow is archived (key=%s)", seed["key"])
        return False
    current = await db.get(FlowDefinitionVersion, flow.current_version_id or "")
    if current is None or current.status != "published":
        return False
    current_definition = dict(current.definition_json or {})
    current_digests = _content_digests(current_definition)
    if digest in current_digests or digest in _content_digests(neutral_seed_wording(current_definition)):
        return False
    admin_owned = str(dict(current.runtime_settings or {}).get("seed_digest") or "") not in current_digests
    drafts = (await db.execute(select(FlowDefinitionVersion).where(
        FlowDefinitionVersion.flow_id == flow.id, FlowDefinitionVersion.status == "draft"))).scalars().all()
    seed_drafts = [item for item in drafts if dict(item.runtime_settings or {}).get("seed")]
    if drafts and not admin_owned and len(seed_drafts) == len(drafts):
        # Only seed drafts are pending on a shipped workflow: the newest seed replaces the oldest of them and is
        # published (nothing is deleted; an admin's own draft still blocks, below).
        version = seed_drafts[0]
        version.definition_json = _placed_definition(seed, current_definition)
        version.validation_report = validate_flow_definition(version.definition_json)
        kept = {key: value for key, value in dict(version.runtime_settings or {}).items() if key != FITTED_KEY}
        version.runtime_settings = {**kept, "seed": marker, "seed_digest": digest,
                                    **({FITTED_KEY: True} if seed.get("fitted") else {})}
        await db.flush()
        await publish_flow_definition_version(db, version_id=version.id, current_user=admin_user,
                                              publish_metadata=publish_metadata, shipped=True)
        logger.info("Phased seed published from its pending seed draft: key=%s", seed["key"])
        return True
    if drafts:
        logger.info("Changed phased seed not applied: a draft is pending (key=%s)", seed["key"])
        return False
    if admin_owned and await _seed_version_exists(db, flow, digest):
        return False
    version = await _add_seed_version(db, flow, seed, digest, admin_user, current_definition, marker=marker)
    if admin_owned:
        logger.info("Changed phased seed waits as a draft: an admin owns the workflow (key=%s)", seed["key"])
        return False
    await publish_flow_definition_version(db, version_id=version.id, current_user=admin_user,
                                          publish_metadata=publish_metadata, shipped=True)
    logger.info("Phased seed published as a new version: key=%s", seed["key"])
    return True


def _content_digests(definition: dict[str, Any]) -> tuple[str, str]:
    # Where the designer draws the boxes is not ownership: a moved box keeps the shipped seed updatable.
    # A seed that ships its own ``layout`` (team-delivery: direction "tb") is digested WITH it; the stored definition's
    # digest is compared both ways, or such a seeded version would count as admin-owned.
    return (definition_digest({key: value for key, value in definition.items() if key != LAYOUT_KEY}),
            definition_digest(definition))


def _placed_definition(seed: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    # The new seed version keeps the boxes the admin placed for the nodes it still has. Not for a composite: its
    # stored graph must stay exactly the compiled composition (``fragments.store`` checks the digest).
    definition = seed["definition"]
    if "definition_source" in seed:
        return definition
    return with_layout(definition, layout_positions(current, frozenset(parse_phased_definition(definition).nodes)))


async def _add_seed_version(db: AsyncSession, flow: FlowDefinition, seed: dict[str, Any], digest: str,
                            admin_user: User, current: dict[str, Any], *, marker: str) -> FlowDefinitionVersion:
    definition = _placed_definition(seed, current)
    version = FlowDefinitionVersion(
        flow_id=flow.id, version=await next_flow_version_number(db, flow_id=flow.id), status="draft",
        definition_json=definition, validation_report=validate_flow_definition(definition),
        publish_metadata={}, runtime_settings=await _seed_settings(db, seed, digest, marker),
        policy_bindings={}, created_by=admin_user.id)
    db.add(version)
    await db.flush()
    return version


async def _seed_version_exists(db: AsyncSession, flow: FlowDefinition, digest: str) -> bool:
    versions = (await db.execute(select(FlowDefinitionVersion.runtime_settings).where(
        FlowDefinitionVersion.flow_id == flow.id))).scalars().all()
    return any(str(dict(item or {}).get("seed_digest") or "") == digest for item in versions)


__all__ = ["AVAILABILITY_OPTIONAL", "compiled_seed", "phased_fragment_seeds", "phased_seeds",
           "seed_phased_fragments", "seed_phased_workflows"]
