# Octryx Knowledge

Internal Python package for immutable evidence references, temporal assessments and graph schema checks. Requires Python 3.12 or later and has no runtime dependencies. Install from the repository with `uv pip install ./backend/knowledge-sdk`. The backend uses the editable package from its lock file.

## Public modules

A host may import the names in `__all__` of the modules listed here. Every other module is internal
and can change without notice.

- `octryx_knowledge`: evidence references and `SchemaRules`
- `octryx_knowledge.assessment`: decision assessment and possible withdrawals
- `octryx_knowledge.code_decisions`: links between decisions and code locations
- `octryx_knowledge.consolidation`: decision histories, signal groups and date rules
- `octryx_knowledge.corrections`: comparison of an answer with a confirmed, cited correction
- `octryx_knowledge.schema`: taxonomy and relation rules, including the cycle check
- `octryx_knowledge.verification`: review status of a confirmed claim

## Trust boundary

An EvidenceRef carries a source ID, revision ID, span ordinal and half-open character offsets. The host loads each reference through the current authorized workspace and principal scope. Never treat an evidence key as permission to read. The key format stays compatible with existing citations. Storage handles, text and titles stay out of the portable reference. An inaccessible, changed or missing span resolves as unavailable.

## Decisions

The host extracts candidate signals from authorized passages. The SDK groups them by revision. Pass the assessment day as `as_of` and the observation day as `observed_on`. The latter defaults to the current UTC day at the host boundary. Neither restores older revisions or historical access. The assessment separates decision, rationale, implementation, effect and counter-evidence. An apparent withdrawal in another revision requires a subject check. Missing dates and bounded searches never prove present validity. English and German phrase matching can miss paraphrases and can conflate unrelated events.

## Graph rules

An optional `schema` in a versioned structured profile accepts `broader` pairs (child, parent) and directed `relations` triples (source type, relation, target type). The host saves these through its existing profile editor. An empty relation list is unconstrained. A nonempty list reports violations without rewriting facts. Cyclic hierarchies are rejected. Observed category pairs remain suggestions until explicitly approved. `cyclic_pairs` names observed pairs that form a cycle with each other or with approved pairs. It is a review hint and changes no status. Individuals searching a term see only the pairs and relations supported by the visible neighbourhood. The graph endpoint accepts `layers=evidence` to isolate literal mentions.

## Verification

Build a wheel and run `python -I -m unittest discover -s backend/knowledge-sdk/tests` in an environment containing only that wheel. The backend integration tests cover ledger authorization, reprocessing, retrieval, decision chains, profile rules and memory. They require an isolated test database for PostgreSQL-specific checks. Use the existing full regression script for repository checks.

## Code decisions

Use `octryx_knowledge.code_decisions.anchor_for(node, history, title=..., text=...)` on authorized
evidence to match a project issue key at the beginning of a title or a repository-relative path
with an exact symbol (path alone for a file). Bare issue numbers and standalone symbol names
are ambiguous. Paths and project keys can still collide across repositories.

`decision_report(context, anchors, observed_on=day, limits=[])` groups signals by revision,
keeps withdrawal and time qualifications and marks possible reasons for human or agent review.
The host owns source authorization, current-revision checks, withdrawal searches and fencing.
The SDK does no I/O. It neither stores claims nor certifies causality or deployment.
