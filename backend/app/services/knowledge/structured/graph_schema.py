"""A live descriptive schema of current, readable evidence and structured facts."""

from collections import Counter, defaultdict

from sqlalchemy import func, or_, select, union

from ....models.project.knowledge_structured import KnowledgeStructuredEdge, KnowledgeStructuredNode
from ..access.authorization import AuthorizedWorkspace
from ..ledger.current_reads import first_mentions
from .read import complete_cites
from .schema_summary import facets as _facets
from .schema_summary import ontology as _ontology
from .schema_summary import relation_examples as _relation_examples
from .schema_summary import taxonomy as _taxonomy
from .source_reads import source_families
from .term_evidence import collect_term_evidence, describe_term_evidence, source_facets
from .workspace_profile import workspace_profile


def _neighbourhood(project, profile, query):
    node, edge = KnowledgeStructuredNode, KnowledgeStructuredEdge
    matches = (
        select(node.node_id)
        .where(node.project_id == project, node.profile == profile,
               func.lower(node.label).contains(query.lower(), autoescape=True))
        .distinct().cte()
    )
    scope = (edge.project_id == project, edge.profile == profile)
    return union(
        select(matches.c.node_id),
        select(edge.source_id).where(*scope, edge.target_id.in_(select(matches))),
        select(edge.target_id).where(*scope, edge.source_id.in_(select(matches))),
    )


async def _visible_nodes(db, project, profile, sources, query):
    node = KnowledgeStructuredNode
    classes = defaultdict(dict)
    nodes = {}
    statement = (
        select(node.node_id, node.node_type, node.layer, node.revision_id, node.label, node.properties)
        .where(node.project_id == project, node.profile == profile)
        .order_by(node.revision_id, node.node_id).execution_options(yield_per=500)
    )
    if query and query.isascii():
        statement = statement.where(node.node_id.in_(_neighbourhood(project, profile, query)))
    rows = await db.stream(statement)
    async for row in rows:
        if row.revision_id not in sources:
            continue
        properties = row.properties or {}
        members = classes[row.layer, row.node_type]
        if row.node_id not in members or members[row.node_id].get("stub"):
            members[row.node_id] = properties
        if row.node_id not in nodes or not properties.get("stub"):
            nodes[row.node_id] = (row.node_type, row.label)
    return classes, nodes


async def _visible_relations(db, project, profile, sources, nodes, matches):
    edge = KnowledgeStructuredEdge
    included = set(matches)
    counts = Counter()
    examples = {}
    if not matches:
        return included, counts, examples
    statement = (
        select(edge.source_id, edge.target_id, edge.edge_type, edge.revision_id, edge.citations)
        .where(edge.project_id == project, edge.profile == profile)
        .order_by(edge.edge_key).execution_options(yield_per=500)
    )
    if len(matches) <= 400:
        statement = statement.where(or_(edge.source_id.in_(matches), edge.target_id.in_(matches)))
    async for row in await db.stream(statement):
        if row.source_id not in nodes or row.target_id not in nodes:
            continue
        if row.source_id not in matches and row.target_id not in matches:
            continue
        cites = complete_cites(row, sources)
        if not cites:
            continue
        included.update((row.source_id, row.target_id))
        origin, target = nodes[row.source_id], nodes[row.target_id]
        key = origin[0], row.edge_type, target[0]
        counts[key] += 1
        examples.setdefault(key, (row.source_id, origin[1], target[1], cites[0]))
    return included, counts, examples


async def _schema_sources(db, auth, profile, query):
    project = auth.project_id
    current = source_families(auth).subquery()
    node = KnowledgeStructuredNode
    indexed = select(node.revision_id).where(node.project_id == project, node.profile == profile).distinct()
    statement = select(current.c.id, current.c.family, current.c.media_type, current.c.id.in_(indexed))
    if query:
        mentions = first_mentions(auth, query).subquery()
        statement = statement.add_columns(mentions.c.ordinal).select_from(
            current.outerjoin(mentions, mentions.c.revision_id == current.c.id)
        )
    sources = set()
    listed = {}
    families = defaultdict(Counter)
    structured = 0
    for row in await db.execute(statement):
        sources.add(row.id)
        if not query or row[4]:
            listed[row.id] = row[4] if query else None
            families[row.family][row.media_type] += 1
            structured += int(row[3])
    return sources, listed, families, structured


async def graph_schema(db, auth: AuthorizedWorkspace, query: str = "") -> dict:
    query = query.strip()
    project = auth.project_id
    active = await workspace_profile(db, project)
    profile = active.profile_id
    sources, listed, families, structured = await _schema_sources(db, auth, profile, query)
    classes, nodes = await _visible_nodes(db, project, profile, sources, query)
    # Keep text-only hits separate. A matching page does not make every fact on it about the term.
    needle = query.casefold()
    matches = {key for key, (_, label) in nodes.items() if needle in label.casefold()}
    included, counts, examples = await _visible_relations(db, project, profile, sources, nodes, matches)
    for group, members in classes.items():
        classes[group] = {key: props for key, props in members.items() if key in included}
    relations = await _relation_examples(db, auth, counts, examples)
    taxonomy = _taxonomy(classes, active.schema)
    ontology = _ontology(classes, counts, active.schema, profile)
    basis, term_evidence = "workspace", None
    if query:
        evidence = await collect_term_evidence(db, project, profile, sources, listed, needle)
        term_evidence = await describe_term_evidence(db, auth, evidence, len(listed), active.schema, profile)
        basis = "label_matches" if matches else "source_evidence" if term_evidence["node_count"] else "none"
        if not matches:
            # No label carries the term: describe it by what its sources state, and say so in the basis.
            taxonomy, ontology = term_evidence["taxonomy"], term_evidence["ontology"]
    taxonomy_basis = ontology_basis = basis
    if term_evidence:
        if not taxonomy["pairs"] and term_evidence["taxonomy"]["pairs"]:
            taxonomy, taxonomy_basis = term_evidence["taxonomy"], "source_evidence"
        if not ontology["checks"] and term_evidence["ontology"]["checks"]:
            ontology, ontology_basis = term_evidence["ontology"], "source_evidence"
    return {
        "workspace_id": project, "profile": profile, "source_count": sum(c.total() for c in families.values()),
        "query": query, "match_count": len(matches),
        "structured_sources": structured, "node_count": len(included), "edge_count": sum(counts.values()),
        "sources": [{"family": kind, "count": sum(media.values()), "formats": dict(sorted(media.items()))}
                    for kind, media in sorted(families.items())],
        "classes": [{"layer": layer, "type": name, "count": len(members), "facets": _facets(members),
                     "matches": len(matches.intersection(members)),
                     "labels": sorted({nodes[k][1] for k in members if k in matches}, key=str.casefold)[:5]
                     if query else []}
                    for (layer, name), members in sorted(classes.items()) if members],
        "source_facets": await source_facets(db, project, listed, families),
        "taxonomy": {**taxonomy, "basis": taxonomy_basis},
        "ontology": {**ontology, "basis": ontology_basis},
        "relations": relations,
        "term_evidence": term_evidence,
    }
