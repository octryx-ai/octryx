"""The typed facts that readable sources mentioning a term state about it, even when no label contains the term."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from sqlalchemy import or_, select

from ....models.project.knowledge_evidence import KnowledgeRevisionScope
from ....models.project.knowledge_structured import KnowledgeStructuredEdge, KnowledgeStructuredNode
from .read import CHUNK, Cite, complete_cites, presented_citations
from .schema_summary import FACETS, category_pair, facets, ontology, ranked_values, relation_examples, taxonomy

# What a node says about itself. Locators (repository, path, page) are left out: they are shared by a whole file.
_STATEMENT_FIELDS = (*FACETS, "name", "title", "description", "default", "allowed_values", "value", "cells")
_MAX_BOUND_IDS = 400


@dataclass
class TermEvidence:
    # (layer, type) -> node id -> the properties the mentioning source states.
    classes: dict = field(default_factory=lambda: defaultdict(dict))
    labels: dict[str, str] = field(default_factory=dict)
    cites: dict[str, Cite] = field(default_factory=dict)
    counts: Counter = field(default_factory=Counter)
    examples: dict = field(default_factory=dict)


def states_term(label: str, properties: dict, needle: str) -> bool:
    if needle in label.casefold():
        return True
    for name in _STATEMENT_FIELDS:
        if name == "value" and properties.get("redacted"):
            continue
        raw = properties.get(name)
        if any(isinstance(v, str) and needle in v.casefold() for v in (raw if isinstance(raw, list) else [raw])):
            return True
    return False


async def _collect_subjects(db, project, profile, mentioned, needle, evidence):
    node = KnowledgeStructuredNode
    statement = (
        select(node.node_id, node.node_type, node.layer, node.revision_id, node.label, node.properties,
               node.span_ordinal, node.line)
        .where(node.project_id == project, node.profile == profile)
        .order_by(node.revision_id, node.node_id).execution_options(yield_per=500)
    )
    if len(mentioned) <= _MAX_BOUND_IDS:
        statement = statement.where(node.revision_id.in_(sorted(mentioned)))
    async for row in await db.stream(statement):
        properties = row.properties or {}
        if row.revision_id not in mentioned or row.node_id in evidence.labels or properties.get("stub"):
            continue
        stated = states_term(row.label, properties, needle)
        # Extractors set ``stub`` to False only on the record that the whole source describes.
        if not stated and properties.get("stub") is not False:
            continue
        evidence.classes[row.layer, row.node_type][row.node_id] = properties
        evidence.labels[row.node_id] = row.label
        evidence.cites[row.node_id] = (
            (row.revision_id, row.span_ordinal, row.line) if stated and row.span_ordinal
            else (row.revision_id, mentioned[row.revision_id], None)
        )


async def _endpoints(db, project, profile, sources, identifiers) -> dict[str, tuple[str, str]]:
    node = KnowledgeStructuredNode
    found, stubs = {}, set()
    wanted = sorted(identifiers)
    for start in range(0, len(wanted), CHUNK):
        rows = await db.execute(
            select(node.node_id, node.node_type, node.label, node.revision_id, node.properties)
            .where(node.project_id == project, node.profile == profile,
                   node.node_id.in_(wanted[start:start + CHUNK]))
            .order_by(node.node_id, node.revision_id)
        )
        for row in rows:
            if row.revision_id not in sources:
                continue
            stub = bool((row.properties or {}).get("stub"))
            # A record's own statement wins over a mention of it.
            if row.node_id not in found or (row.node_id in stubs and not stub):
                found[row.node_id] = (row.node_type, row.label)
                (stubs.add if stub else stubs.discard)(row.node_id)
    return found


async def _collect_relations(db, project, profile, sources, mentioned, evidence):
    edge, subjects = KnowledgeStructuredEdge, evidence.labels
    if not subjects:
        return
    statement = (
        select(edge.source_id, edge.target_id, edge.edge_type, edge.revision_id, edge.citations)
        .where(edge.project_id == project, edge.profile == profile)
        .order_by(edge.edge_key).execution_options(yield_per=500)
    )
    if len(subjects) <= _MAX_BOUND_IDS:
        bound = sorted(subjects)
        statement = statement.where(or_(edge.source_id.in_(bound), edge.target_id.in_(bound)))
    accepted = []
    async for row in await db.stream(statement):
        if row.source_id not in subjects and row.target_id not in subjects:
            continue
        # A relation stated by one source needs that source to mention the term; a computed one has no single source.
        if row.revision_id is not None and row.revision_id not in mentioned:
            continue
        cites = complete_cites(row, sources)
        if cites:
            accepted.append((row.source_id, row.edge_type, row.target_id, cites[0]))
    names = await _endpoints(db, project, profile, sources, {key for row in accepted for key in (row[0], row[2])})
    for source, relation, target, cite in accepted:
        if source not in names or target not in names:
            continue
        key = names[source][0], relation, names[target][0]
        evidence.counts[key] += 1
        evidence.examples.setdefault(key, (source, names[source][1], names[target][1], cite))


async def collect_term_evidence(db, project, profile, sources, mentioned, needle) -> TermEvidence:
    evidence = TermEvidence()
    if mentioned:
        await _collect_subjects(db, project, profile, mentioned, needle, evidence)
        await _collect_relations(db, project, profile, sources, mentioned, evidence)
    return evidence


def record_hierarchy(classes):
    grouped = defaultdict(dict)
    for group, members in classes.items():
        _, record_type = group
        for key, props in members.items():
            if category_pair(props):
                grouped[group][key] = props
            elif props.get("stub") is False and isinstance(props.get("type"), str):
                grouped[group][key] = {"category": record_type, "subcategory": props["type"]}
    return grouped


async def describe_term_evidence(db, auth, evidence: TermEvidence, source_count: int, rules, version: str) -> dict:
    hierarchy_classes = record_hierarchy(evidence.classes)
    hierarchy = taxonomy(hierarchy_classes, rules)
    first = {}
    for members in hierarchy_classes.values():
        for identifier, properties in members.items():
            pair = category_pair(properties)
            if pair:
                first.setdefault(pair, identifier)
    shown = {(row["child"], row["parent"]): first[row["child"], row["parent"]] for row in hierarchy["pairs"]}
    proofs = await presented_citations(db, auth, [evidence.cites[key] for key in shown.values()])
    for row in hierarchy["pairs"]:
        identifier = shown[row["child"], row["parent"]]
        proof = proofs.get(evidence.cites[identifier])
        row["example"] = {"node_id": identifier, "label": evidence.labels[identifier],
                          "citation": proof["citation"]} if proof else None
    return {
        "source_count": source_count,
        "node_count": len(evidence.labels),
        "edge_count": evidence.counts.total(),
        "classes": [{"layer": layer, "type": name, "count": len(members), "facets": facets(members)}
                    for (layer, name), members in sorted(evidence.classes.items())],
        "taxonomy": hierarchy,
        "ontology": ontology(evidence.classes, evidence.counts, rules, version),
        "relations": await relation_examples(db, auth, evidence.counts, evidence.examples),
    }


async def source_facets(db, project, listed, families) -> list[dict]:
    kinds, media, products, versions = Counter(), Counter(), Counter(), Counter()
    for family, formats in families.items():
        kinds[family] += formats.total()
        media.update(formats)
    if listed:
        scope = KnowledgeRevisionScope
        for row in await db.execute(
            select(scope.revision_id, scope.products, scope.version).where(scope.project_id == project)
        ):
            if row.revision_id not in listed:
                continue
            products.update({name for name in row.products or () if isinstance(name, str) and name})
            if row.version:
                versions[row.version] += 1
    return [ranked_values(name, counts) for name, counts in (
        ("family", kinds), ("media_type", media), ("product", products), ("version", versions)) if counts]


__all__ = ["TermEvidence", "collect_term_evidence", "describe_term_evidence", "source_facets", "states_term"]
