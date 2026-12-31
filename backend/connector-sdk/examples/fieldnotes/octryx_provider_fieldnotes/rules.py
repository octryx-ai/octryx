"""Check the state of an imported note in this run's workspace."""

from .catalog import TICKET

CONDITIONS = {"fieldnotes.state": "work_state"}


def matches(event, target):
    from app.services.workflow_runs.watch_matching import same_value

    return bool(TICKET.fullmatch(event.ticket_key or "") and same_value(event.ticket_key, target.get("ticket_key"))
                and same_value(event.work_state, target.get("work_state")))


async def observed(db, run, condition, params):
    from app.models import WorkItem
    from app.services.workflow_runs.watch_matching import same_value

    item = await db.get(WorkItem, run.work_item_id) if run.work_item_id else None
    return bool(item and run.project_id and item.project_id == run.project_id and item.source_type == "fieldnotes"
                and condition in CONDITIONS and same_value(item.work_state, params.get("work_state")))
