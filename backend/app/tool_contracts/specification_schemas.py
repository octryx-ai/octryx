"""Closed, bounded JSON schemas of the specification proposals and the submit tool of each kind."""

from __future__ import annotations


def text(limit: int) -> dict:
    return {"type": "string", "minLength": 1, "maxLength": limit}


def items(value: dict, minimum=0, maximum=10, *, unique=False) -> dict:
    return {"type": "array", "items": value, "minItems": minimum, "maxItems": maximum,
            **({"uniqueItems": True} if unique else {})}


def obj(**properties) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def identifier(prefix: str) -> dict:
    return {**text(7), "pattern": f"^{prefix}[1-9][0-9]{{0,2}}$"}


KEY = {**text(128), "pattern": r"^[A-Za-z0-9][A-Za-z0-9._:-]*$"}
QUESTION = obj(id=identifier("Q"), text=text(500))
CLAIMS = items(obj(id=identifier("CL"), text=text(1000),
                   evidence_keys=items(KEY, 1, 8, unique=True)), 1, 20)
CONTRADICTIONS = items(obj(claim_ids=items(identifier("CL"), 2, 8, unique=True), summary=text(1000)))
UNCERTAINTY = items(obj(claim_ids=items(identifier("CL"), 0, 8, unique=True), text=text(1000)))
SCHEMAS = {
    "idea_frame": obj(schema_version={"const": "idea_frame/v1"}, summary=text(1000), problem=text(1000),
        desired_outcome=text(1000), scope=obj(in_scope=items(text(500), 1), out_of_scope=items(text(500))),
        constraints=items(text(500)), open_questions=items(QUESTION),
        deferred_questions=items(obj(id=identifier("Q"), text=text(500), reason=text(1000)))),
    "research_plan": obj(schema_version={"const": "research_plan/v1"},
        questions=items(obj(id=identifier("RQ"), text=text(500)), 1),
        source_kinds={"const": ["knowledge"]}, egress={"const": "none"}),
    "research_brief": obj(schema_version={"const": "research_brief/v1"}, summary=text(2000),
        claims=CLAIMS, contradictions=CONTRADICTIONS, uncertainty=UNCERTAINTY),
    "spec": obj(schema_version={"const": "spec/v1"}, summary=text(1000),
        stories=items(obj(id=identifier("ST"), as_a=text(300), i_want=text(500), so_that=text(500)), 1),
        criteria=items(obj(id=identifier("AC"), story_ids=items(identifier("ST"), 1, 10, unique=True),
                           given=text(1000), when=text(1000), then=text(1000)), 1, 20),
        nfrs=items(obj(id=identifier("NFR"), text=text(1000))),
        risks=items(obj(id=identifier("RISK"), text=text(1000))),
        documentation_audience=obj(semantics={"const": "workspace_readers"}, description=text(500)),
        claims=CLAIMS, contradictions=CONTRADICTIONS, uncertainty=UNCERTAINTY, open_questions=items(QUESTION)),
}
TOOLS = {kind: f"submit_{kind}" for kind in SCHEMAS}

__all__ = [
    "CLAIMS",
    "CONTRADICTIONS",
    "KEY",
    "QUESTION",
    "SCHEMAS",
    "TOOLS",
    "UNCERTAINTY",
    "identifier",
    "items",
    "obj",
    "text",
]
