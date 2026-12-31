"""Route questions only to an installed source with a governed reply operation."""

from app.connector_registry import providers, resolve


async def ask_reporter(db, *, item, analysis, ask, actor_id, confirmed_by_person=False):
    spec = providers().get(item.source_type)
    if not spec or not spec.reporter:
        return {"state": "skipped", "reason": "reporter_not_supported"}
    return await resolve(spec.reporter)(
        db, item=item, analysis=analysis, ask=ask, actor_id=actor_id, confirmed_by_person=confirmed_by_person
    )


async def post_proposed_questions(db, *, item, analysis, ask, person_id):
    if (analysis.reporter_question or {}).get("state") != "proposed":
        return {"state": "skipped", "reason": "nothing_proposed"}
    return await ask_reporter(db, item=item, analysis=analysis, ask=ask, actor_id=person_id, confirmed_by_person=True)
