"""A review follows only its own linked note. Ignore arbitrary links in the prompt."""

import asyncio

from .catalog import load


async def read_pages(db, run, names):
    from app.models import WorkItem

    item = await db.get(WorkItem, run.work_item_id) if run.work_item_id else None
    if not item or item.source_type != "fieldnotes" or not run.project_id or item.project_id != run.project_id:
        return [], []
    book = await asyncio.to_thread(load, run.project_id)
    note = book.notes.get(item.source_key) if book else None
    if not note:
        return [], ["Linked field note unavailable"]
    return [{"page": item.source_key, "title": note["title"], "text": note["description"]}], []
