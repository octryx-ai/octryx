"""The agenda worker creates one agenda per local day and one active shift, and only for workers on duty."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import AgentWorker, Project, WorkerDailyAgenda, WorkerShift
from app.services.worker_shift_service import process_due_worker_agendas


async def _worker(db, **fields) -> str:
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    worker = AgentWorker(id=str(uuid.uuid4()), project_id=project.id, role="Ops", is_active=True, **fields)
    db.add(worker)
    await db.commit()
    return worker.id


async def _rows(db, model, worker_id: str) -> list:
    return list((await db.execute(select(model).where(model.worker_id == worker_id))).scalars().all())


@pytest.mark.asyncio
async def test_a_second_run_creates_neither_agenda_nor_shift_again(db):
    worker_id = await _worker(db, name="Always On", schedule_type="always_on")
    factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)

    await process_due_worker_agendas(factory)
    second = await process_due_worker_agendas(factory)

    assert second["agendas_created"] == 0
    assert second["shifts_started"] == 0
    agenda = (await _rows(db, WorkerDailyAgenda, worker_id))
    assert [item["source"] for item in agenda[0].agenda_items] == ["default"]
    assert len(agenda) == 1
    assert [row.status for row in await _rows(db, WorkerShift, worker_id)] == ["active"]


@pytest.mark.asyncio
async def test_a_worker_off_duty_gets_an_agenda_but_no_shift(db):
    worker_id = await _worker(
        db, name="Off Duty", schedule_type="on_call", on_call_schedule={"enabled": False}, report_schedule="09:00"
    )
    factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)

    await process_due_worker_agendas(factory)

    agenda = (await _rows(db, WorkerDailyAgenda, worker_id))[0]
    assert [item["type"] for item in agenda.agenda_items] == ["shift_check", "report"]
    assert await _rows(db, WorkerShift, worker_id) == []
