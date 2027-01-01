"""Describe a set of typed facts: categorical facets, category hierarchy, classes and relation checks."""

from __future__ import annotations

from collections import Counter, defaultdict

from .read import presented_citations

# Only categorical metadata, never arbitrary configuration values or free text.
FACETS = ("type", "category", "subcategory", "status", "state", "priority", "labels", "unit")
MAX_VALUES = 20
MAX_VALUE_CHARS = 100


def ranked_values(field: str, counts: Counter) -> dict:
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return {"field": field, "distinct": len(counts),
            "values": [{"name": value, "count": count} for value, count in ranked[:MAX_VALUES]]}


def facets(members) -> list[dict]:
    groups = defaultdict(Counter)
    for properties in members.values():
        if properties.get("stub"):
            continue
        for field in FACETS:
            raw = properties.get(field)
            values = raw if isinstance(raw, list) else [raw]
            for value in {v.strip() for v in values if isinstance(v, str) and 0 < len(v.strip()) <= MAX_VALUE_CHARS}:
                groups[field][value] += 1
    return [ranked_values(field, counts) for field, counts in sorted(groups.items())]


def category_pair(props) -> tuple[str, str] | None:
    pair = props.get("subcategory"), props.get("category")
    if props.get("stub") or not all(isinstance(v, str) and 0 < len(v.strip()) <= MAX_VALUE_CHARS for v in pair):
        return None
    child, parent = (value.strip() for value in pair)
    return (child, parent) if child.casefold() != parent.casefold() else None


def taxonomy(classes, rules) -> dict:
    # Count co-occurrences only inside the already authorized set of facts.
    pairs = Counter()
    for members in classes.values():
        pairs.update(pair for pair in map(category_pair, members.values()) if pair)
    parents = defaultdict(set)
    for child, parent in pairs:
        parents[child.casefold()].add(parent.casefold())
    approved = set(rules.broader)
    cyclic = rules.cyclic_pairs(pairs)
    ranked = sorted(pairs, key=lambda pair: (-pairs[pair], pair))
    return {
        "distinct": len(pairs),
        "truncated": len(pairs) > MAX_VALUES,
        "cyclic_count": len(cyclic),
        "pairs": [
            {"child": child, "parent": parent, "count": pairs[child, parent],
             "status": "approved" if (child, parent) in approved else "suggested",
             "ambiguous": len(parents[child.casefold()]) > 1,
             "cyclic": (child, parent) in cyclic}
            for child, parent in ranked[:MAX_VALUES]
        ],
    }


def ontology(classes, counts, rules, version: str) -> dict:
    described = []
    for (layer, name), members in sorted(classes.items()):
        if not members:
            continue
        stated = [props for props in members.values() if not props.get("stub")]
        attributes = Counter(
            key for props in stated for key, value in props.items()
            if key != "stub" and value not in (None, "", [])
        )
        described.append({
            "layer": layer, "type": name, "count": len(members), "described": len(stated),
            "attributes": [{"name": key, "count": count} for key, count in sorted(attributes.items())],
        })
    return {
        "version": version,
        "classes": described,
        "relation_rules": {"state": "configured" if rules.relations else "not_configured",
                           "count": len(rules.relations)},
        "checks": [
            {"source": left, "relation": kind, "target": right,
             "status": rules.classify(left, kind, right), "count": count}
            for (left, kind, right), count in sorted(counts.items())
        ],
    }


async def relation_examples(db, auth, counts, examples) -> list[dict]:
    proofs = await presented_citations(db, auth, [example[3] for example in examples.values()])
    relations = []
    for (source, relation, target), count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])):
        identifier, left, right, cite = examples[source, relation, target]
        relations.append({
            "source": source, "relation": relation, "target": target, "count": count,
            "example": {"node_id": identifier, "from": left, "to": right,
                        "citation": proofs[cite]["citation"]} if cite in proofs else None,
        })
    return relations


__all__ = [
    "FACETS",
    "MAX_VALUES",
    "category_pair",
    "facets",
    "ontology",
    "ranked_values",
    "relation_examples",
    "taxonomy",
]
