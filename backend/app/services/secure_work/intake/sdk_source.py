"""Connector SDK bridge. Workspace ACLs, credentials, scheduling and persistence stay in the host."""

from dataclasses import asdict

from fastapi import HTTPException
from octryx_connectors import Connector

from ....models import AuditLog, User, WorkItemSyncConfig
from ...rest_connector.intake_listing import IntakeCallContext, acting_role, read_pages, resolve_list
from . import pipeline, task_schedule
from .discovery import WORK_STATES
from .errors import IntakeSourceError, source_error
from .protocol import Listed
from .runs import TRIGGER_SCHEDULED
from .schedule import ScheduleError, with_schedule


class SdkSource:
    connector = key_field = None
    what_keys = ()
    analyzes_after_sync = False

    def __init__(self, spec: Connector):
        self.spec = spec
        self.source_type = spec.key
        self.label = spec.label
        self.sync_audit_action = f"secure_work.{spec.key}.synced"

    def scope_key(self, item):
        return item.source_instance

    def wants_auto_analysis(self, item, settings, options):
        return False

    def draft_what(self, row):
        return {}, {}

    async def _resolve(self, db, workspace):
        feed = self.spec.work
        definition, operation = await resolve_list(db, workspace, self.source_type, feed.operation)
        return definition, operation, acting_role(operation, feed.role, workspace)

    async def workspace_connections(self, db, project_id):
        try:
            definition, _, _ = await self._resolve(db, project_id)
        except IntakeSourceError:
            return []
        return [{"id": definition.key, "name": definition.name, "scope": "workspace"}]

    async def require_connection(self, db, project_id, connection_id):
        if connection_id != self.source_type:
            raise HTTPException(422, "Select the connection declared by this connector")
        try:
            await self._resolve(db, project_id)
        except IntakeSourceError as exc:
            raise source_error(exc) from None

    async def discover(self, db, project_id, connection_id):
        await self.require_connection(db, project_id, connection_id)
        return {
            "source_type": self.source_type,
            "version": self.spec.version,
            "work_states": WORK_STATES,
            "operation": self.spec.work.operation,
            "write_operations": [],
        }

    async def count(self, db, project_id, connection_id, what):
        return {"count": None, "reason": "not_counted"}

    async def save(self, db, *, user, project_id, draft, how, name, row):
        if draft.get("what") or (draft.get("how") or {}).get("write_back"):
            raise HTTPException(422, "This connector defines its own read-only operation")
        if row is not None and (row.source_type != self.source_type or row.project_id != project_id):
            raise HTTPException(409, "The intake belongs to a different source or workspace")
        try:
            options = with_schedule({"connector_version": self.spec.version}, draft.get("schedule"))
        except ScheduleError as exc:
            raise HTTPException(422, str(exc)) from None
        if row is None:
            row = WorkItemSyncConfig(
                project_id=project_id,
                source_type=self.source_type,
                created_by=user.id,
                source_instance=f"{project_id}:{self.source_type}",
                connection_id=self.source_type,
                is_active=False,
            )
            db.add(row)
        elif (row.sync_options_json or {}).get("connector_version") != self.spec.version:
            row.is_active = False
        row.name, row.updated_by, row.sync_options_json = name[:220], user.id, options
        await db.flush()
        await self.reschedule(db, row=row, user=user)
        db.add(
            AuditLog(
                user_id=user.id,
                project_id=project_id,
                resource_type="work_item_sync_config",
                resource_id=row.id,
                action=f"secure_work.{self.source_type}.configured",
                details={"version": self.spec.version},
            )
        )
        return row

    async def reschedule(self, db, *, user, row):
        await task_schedule.schedule(db, row, user, label=self.label)

    async def run_scheduled(self, db, *, task, task_run):
        row = await db.get(WorkItemSyncConfig, task.config["sync_config_id"])
        user = await db.get(User, task.owner_id)
        if (
            not row
            or not row.is_active
            or row.source_type != self.source_type
            or row.project_id != task.project_id
            or not user
            or not user.is_active
        ):
            raise ValueError("Invalid connector schedule")
        result = await self.sync(db, user=user, row=row, trigger=TRIGGER_SCHEDULED)
        return {"mode": task.task_type, "sync_config_id": row.id, "summary": result["summary"]}

    def intake_of(self, row):
        if (
            row.connection_id != self.source_type
            or (row.sync_options_json or {}).get("connector_version") != self.spec.version
        ):
            raise HTTPException(409, "Save and preview the current connector version first")
        return {"max_items": 500}

    async def read(self, db, row, intake, *, dry_run, user):
        definition, operation, role = await self._resolve(db, row.project_id)
        context = IntakeCallContext(user_id=user.id, project_id=row.project_id, db=db, acting_role=role)
        page = await read_pages(
            db,
            definition=definition,
            operation=operation,
            context=context,
            arguments={},
            max_items=intake["max_items"],
            max_pages=10,
        )
        try:
            items = self.spec.work.items(page.records)
        except Exception:
            raise IntakeSourceError("connector_mapping_failed", "Check the connector's record mapping") from None
        return Listed(
            entries=[(operation.op_key, asdict(item)) for item in items],
            complete=page.complete and not page.dropped,
            instance=row.source_instance,
            counts={"dropped_out_of_scope": page.dropped},
        )

    def payload(self, row, listed, group, record, intake):
        return {
            "project_id": row.project_id,
            "sync_config_id": row.id,
            "source_type": self.source_type,
            "source_instance": listed.instance,
            "source_id": record["key"],
            "source_key": record["key"],
            "title": record["title"],
            "source_status": record["status"],
            "work_state": "intake",
            "description": record["description"],
            "assignee": record["assignee"] or None,
            "source_url": record["url"] or None,
            "_fields": {"operation": group},
        }

    def is_closed(self, record, intake):
        return record["closed"]

    def in_scope(self, item, listed):
        # A list may be filtered. Only an explicit close event can finish an existing item.
        return False

    def query_preview(self, intake):
        return self.spec.work.operation

    def summary_extra(self, listed, intake):
        return {"connector_version": self.spec.version}

    async def preview(self, db, *, user, row):
        return await pipeline.run_intake(db, source=self, row=row, user=user, dry_run=True)

    async def sync(self, db, *, user, row, trigger):
        return await pipeline.run_intake(db, source=self, row=row, user=user, dry_run=False, trigger=trigger)
