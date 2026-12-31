from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass, field

from app.services.worker_pool.scaling import WorkerPoolAutoscaler

from .bootstrap import seed_database
from .chat_frontend_build import ensure_chat_frontend_built
from .config import get_settings
from .db.startup import ensure_runtime_database_ready
from .plugins import plugin_manager
from .runtime_toggles import (
    background_workers_enabled,
    knowledge_projection_enabled,
    knowledge_source_sync_scheduler_enabled,
)
from .scheduler import TaskScheduler
from .services.analytics.service import AnalyticsWorker
from .services.approval_resolution.stale_expiry import StaleApprovalExpiryWorker
from .services.browser_automation import browser_automation_manager
from .services.channel_config.runtime_sync import ChannelReconciler
from .services.channel_router_runtime import channel_message_router
from .services.check_proposals.proof import prove_due
from .services.check_proposals.worker import draft_due
from .services.connector_health import ConnectorHealthWorker
from .services.connector_test_service import run_connector_connection_test
from .services.data_access import platform_maintenance
from .services.database_tool_service import refresh_due_database_health
from .services.decisions.flusher import decision_flusher
from .services.device_contracts.workflows import DeviceWorkflows
from .services.durable_process_runtime import configure_durable_process_runtime
from .services.flows.trigger_dispatch import TriggerDispatchWorker
from .services.flows.trigger_octryx_pool import sweep as sweep_stalled_pool
from .services.inbound_alerts.change_poller import ChangeSourcePollWorker, change_fetchers
from .services.integration_catalog.review import ReviewChecksFactory, with_integrations
from .services.interactive_python import interactive_python_manager
from .services.knowledge.projection.worker import KnowledgeProjectionWorker
from .services.knowledge.retention.scheduled import KnowledgeRetentionReconcileWorker
from .services.knowledge.sources.sync.scheduler import KnowledgeSourceSyncScheduler
from .services.lsp import lsp_manager
from .services.mobile.push import MobilePushSweeper
from .services.model_gateway.lifecycle import start_model_gateway, stop_model_gateway
from .services.notification_delivery import NotificationDeliveryWorker
from .services.observability import render_prometheus_metrics, run_platform_health_checks
from .services.observability.health_checks import evaluate_platform_health_summary
from .services.outbound_webhook import OutboundWebhookWorker
from .services.persistent_process_runtime import configure_persistent_process_runtime
from .services.pr_review_bot.worker import PrReviewSyncWorker
from .services.privacy import RetentionWorker
from .services.problems.alerts import ProblemAlertWorker
from .services.provider_setup.bundled_litellm import register_at_startup
from .services.pty import pty_manager
from .services.pull_request_hosts.reader import read_pull_request_host
from .services.restart_recovery.interrupted_turns import settle_interrupted_turns
from .services.runtime_ownership.worker import RuntimeOwnershipWorker
from .services.secret import SecretExpiryWorker
from .services.secure_work.intake.registry import sync_task_types
from .services.secure_work.pull_requests.refresh_worker import PullRequestRefreshWorker
from .services.session.remote_stop import RemoteTurnStopWatcher
from .services.session_transcripts.retention import purge_expired as purge_transcripts
from .services.session_workspace.workspace import SessionWorkspaceCleanupWorker
from .services.skill_catalog.upstream_worker import SkillUpstreamWorker
from .services.sla import SLAMonitorWorker
from .services.work_item_analysis.auto_start import auto_analyze_after_sync
from .services.worker import refresh_all_workers_on_startup
from .services.worker_monitor_service import WorkerMonitorWorker
from .services.worker_reporting import WorkerReportWorker
from .services.worker_shift_service import WorkerAgendaWorker
from .services.workflow_runs import device_events
from .services.workflow_runs.review.runner import ReviewWorker
from .services.workflow_runs.sweep import WorkflowRunSweepWorker
from .services.workflow_runs.watch import WatchPollWorker
from .services.workspace_integrations.invocations.callbacks import process_invocation_callbacks
from .session_host import SessionHost, build_session_host
from .workflow_host import WorkflowActions, build_workflow_actions

logger = logging.getLogger(__name__)
STARTUP_REASON = "startup: seeding and init_db"
WORKERS_REASON = "platform background workers: queues, schedules, sweeps and pollers of every Workspace"


async def _seed_as_platform(db) -> None:
    async with platform_maintenance(STARTUP_REASON):
        await seed_database(db)

HEALTH_LOOP_SECONDS = 30.0

@dataclass(slots=True)
class PlatformRuntime:
    async_session_factory: object
    task_scheduler: TaskScheduler
    retention_worker: RetentionWorker
    notification_delivery_worker: NotificationDeliveryWorker
    outbound_webhook_worker: OutboundWebhookWorker
    connector_health_worker: ConnectorHealthWorker
    analytics_worker: AnalyticsWorker
    knowledge_projection_worker: KnowledgeProjectionWorker
    worker_monitor_worker: WorkerMonitorWorker
    worker_agenda_worker: WorkerAgendaWorker
    worker_report_worker: WorkerReportWorker
    worker_pool_worker: WorkerPoolAutoscaler
    sla_monitor_worker: SLAMonitorWorker
    secret_expiry_worker: SecretExpiryWorker
    session_workspace_cleanup_worker: SessionWorkspaceCleanupWorker
    # Always started: holds this process's liveness lease and settles orphaned turns.
    runtime_ownership_worker: RuntimeOwnershipWorker
    # Started only when OCTRYX_ENABLE_KNOWLEDGE_SOURCE_SYNC_SCHEDULER is on (default off).
    knowledge_source_sync_scheduler: KnowledgeSourceSyncScheduler | None = None
    # Expires stale pending approvals; idle when approval_pending_ttl_hours is 0.
    stale_approval_expiry_worker: StaleApprovalExpiryWorker | None = None
    # Reconciles every Workspace with a knowledge retention policy (report-only), daily by default.
    knowledge_retention_reconcile_worker: KnowledgeRetentionReconcileWorker | None = None
    # Reminds and times out waiting workflow-run nodes.
    workflow_run_sweep_worker: WorkflowRunSweepWorker | None = None
    # The poll fallback of watched external states (PR, CI, ticket) every 5 minutes.
    workflow_run_watch_worker: WatchPollWorker | None = None
    # Recorded pull requests read from their host: open ones every 15 minutes, requested ones next minute.
    pull_request_refresh_worker: PullRequestRefreshWorker | None = None
    workflow_run_review_worker: ReviewWorker | None = None
    # The PR review bot's hourly pull request sync (repositories with the bot's sync trigger on).
    pr_review_sync_worker: PrReviewSyncWorker | None = None
    # Skill catalog scheduled upstream check; interval from the catalog settings.
    skill_upstream_worker: SkillUpstreamWorker | None = None
    # External changes as an inbound webhook source (read every 5 minutes).
    change_source_poll_worker: ChangeSourcePollWorker | None = None
    # Starts flows whose When matches a change from the trigger outbox (woken after each commit that emitted one).
    trigger_dispatch_worker: TriggerDispatchWorker | None = None
    # Always started: this process's channels follow the channel_configs rows.
    channel_reconciler: ChannelReconciler | None = None
    # Always started: cancels local turns another process was asked to stop.
    remote_stop_watcher: RemoteTurnStopWatcher | None = None
    # Octryx Mobile: notifications on paired phones (idle while push is not configured).
    mobile_push_sweeper: MobilePushSweeper | None = None
    # run and device-job problems announced to Workspace admins, channels and webhooks.
    problem_alert_worker: ProblemAlertWorker | None = None
    # Emits octryx.pool.stalled for pool entries nobody took in time (every minute).
    device_workflows: DeviceWorkflows = device_events
    sessions: SessionHost = field(default_factory=build_session_host)
    workflow_actions: WorkflowActions = field(default_factory=build_workflow_actions)
    _background_workers_started: bool = field(default=False, init=False)
    _health_loop_task: asyncio.Task | None = field(default=None, init=False)
    _knowledge_projection_started: bool = field(default=False, init=False)
    _source_sync_scheduler_started: bool = field(default=False, init=False)
    _channel_router_started: bool = field(default=False, init=False)

    async def startup(self) -> None:
        ensure_chat_frontend_built()
        # The schema comes first: the maintenance audit row needs its table.
        await ensure_runtime_database_ready(self.async_session_factory, seed_database=_seed_as_platform)
        async with platform_maintenance(STARTUP_REASON):
            await self._prepare_database()
        async with platform_maintenance(WORKERS_REASON):
            await self._start_workers()

    async def _prepare_database(self) -> None:
        async with self.async_session_factory() as db:
            if background_workers_enabled():
                refreshed_workers = await refresh_all_workers_on_startup(db)
                logger.info("Worker startup refresh completed", extra={"workers_refreshed": refreshed_workers})
            # Reset circuit breakers on startup so stale errors from previous
            # deployments do not block connector tools indefinitely.
            try:
                from sqlalchemy import text as _text

                await db.execute(
                    _text(
                        "UPDATE circuit_breaker_states "
                        "SET state='closed', failure_count=0, last_error=NULL, next_retry_at=NULL "
                        "WHERE state != 'closed'"
                    )
                )
                await db.commit()
                logger.info("Circuit breakers reset on startup")
            except Exception:
                pass
            await register_at_startup(db)
        await self._sync_image_plugins()

    async def _start_workers(self) -> None:
        workers_enabled = background_workers_enabled()
        await self.runtime_ownership_worker.start()
        if self.remote_stop_watcher is not None:
            await self.remote_stop_watcher.start()
        await start_model_gateway()  # every process calls LiteLLM, so each one probes it itself
        decision_flusher.start()
        await self._initialize_channels()

        if workers_enabled:
            self._background_workers_started = True
            await self._start_background_workers(knowledge_projection_enabled=knowledge_projection_enabled())
            if self.mobile_push_sweeper is not None:
                await self.mobile_push_sweeper.start()
            self._health_loop_task = asyncio.create_task(self._health_loop(), name="platform-health-loop")

    async def _sync_image_plugins(self) -> None:
        from .runtime_toggles import SKIP_IMAGE_PLUGINS_ENV, env_flag
        from .services.plugins.image import sync_image_plugins

        if env_flag(SKIP_IMAGE_PLUGINS_ENV):
            return
        try:
            await sync_image_plugins(self.async_session_factory)
        except Exception:  # noqa: BLE001
            logger.exception("Image plugins could not be synced")

    async def _health_loop(self) -> None:
        while True:
            try:
                await self.health_checks(app_version="")
            except Exception:  # noqa: BLE001 - the next round tries again
                logger.warning("Platform health loop round failed", exc_info=True)
            await asyncio.sleep(HEALTH_LOOP_SECONDS)

    async def shutdown(self) -> None:
        if self._health_loop_task is not None:
            self._health_loop_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._health_loop_task
            self._health_loop_task = None
        await self.runtime_ownership_worker.stop()
        if self.remote_stop_watcher is not None:
            await self.remote_stop_watcher.stop()
        if self.mobile_push_sweeper is not None:
            await self.mobile_push_sweeper.stop()
        await decision_flusher.stop()
        if self._background_workers_started:
            await self._stop_background_workers()
            self._background_workers_started = False
        await self._stop_channels()
        await stop_model_gateway()
        await browser_automation_manager.stop_all()
        await interactive_python_manager.stop_all()
        await lsp_manager.stop_all()
        pty_manager.stop_all()
        await plugin_manager.stop_all()

    async def health_checks(self, *, app_version: str) -> dict[str, object]:
        checks = await run_platform_health_checks(
            self.async_session_factory,
            task_scheduler=self.task_scheduler,
            channel_router=channel_message_router,
            retention_worker=self.retention_worker,
            outbound_webhook_worker=self.outbound_webhook_worker,
            connector_health_worker=self.connector_health_worker,
            analytics_worker=self.analytics_worker,
            worker_monitor_worker=self.worker_monitor_worker,
            worker_agenda_worker=self.worker_agenda_worker,
            worker_report_worker=self.worker_report_worker,
            worker_pool_worker=self.worker_pool_worker,
            sla_monitor_worker=self.sla_monitor_worker,
            secret_expiry_worker=self.secret_expiry_worker,
            session_workspace_cleanup_worker=self.session_workspace_cleanup_worker,
        )
        summary = evaluate_platform_health_summary(checks)
        return {
            "status": summary["status"],
            "version": app_version,
            "summary": summary,
            "checks": checks,
            "configuration": {"security_defaults": get_settings().security_defaults_report()},
        }

    async def metrics_payload(self) -> str:
        return await render_prometheus_metrics(
            self.async_session_factory,
            task_scheduler=self.task_scheduler,
            channel_router=channel_message_router,
            retention_worker=self.retention_worker,
            outbound_webhook_worker=self.outbound_webhook_worker,
            connector_health_worker=self.connector_health_worker,
            analytics_worker=self.analytics_worker,
            worker_monitor_worker=self.worker_monitor_worker,
            worker_agenda_worker=self.worker_agenda_worker,
            worker_report_worker=self.worker_report_worker,
            worker_pool_worker=self.worker_pool_worker,
            sla_monitor_worker=self.sla_monitor_worker,
            secret_expiry_worker=self.secret_expiry_worker,
            session_workspace_cleanup_worker=self.session_workspace_cleanup_worker,
        )

    async def _initialize_channels(self) -> None:
        if self.channel_reconciler is None:
            self.channel_reconciler = ChannelReconciler(self.async_session_factory)
        await self.channel_reconciler.reconcile_once()
        await channel_message_router.start(self.async_session_factory)
        self._channel_router_started = True
        await self.channel_reconciler.start()

    async def _stop_channels(self) -> None:
        if self.channel_reconciler is not None:
            await self.channel_reconciler.stop()
        if self._channel_router_started:
            await channel_message_router.stop()
            self._channel_router_started = False

    def _scheduled_workers(self):
        return (
            self.stale_approval_expiry_worker,
            self.knowledge_retention_reconcile_worker,
            self.workflow_run_sweep_worker,
            self.workflow_run_watch_worker,
            self.pull_request_refresh_worker,
            self.workflow_run_review_worker,
            self.pr_review_sync_worker,
            self.worker_monitor_worker,
            self.worker_agenda_worker,
            self.worker_report_worker,
            self.worker_pool_worker,
            self.sla_monitor_worker,
        )

    async def _start_background_workers(self, *, knowledge_projection_enabled: bool) -> None:
        await self.task_scheduler.start()
        await self.retention_worker.start()
        await self.notification_delivery_worker.start()
        await self.outbound_webhook_worker.start()
        await self.connector_health_worker.start()
        await self.analytics_worker.start()
        if knowledge_projection_enabled:
            await self.knowledge_projection_worker.start()
            self._knowledge_projection_started = True
        if self.knowledge_source_sync_scheduler is not None and knowledge_source_sync_scheduler_enabled():
            await self.knowledge_source_sync_scheduler.start()
            self._source_sync_scheduler_started = True
        for worker in self._scheduled_workers():
            if worker is not None:
                await worker.start()
        if self.problem_alert_worker is not None:
            await self.problem_alert_worker.start()
        await self.secret_expiry_worker.start()
        await self.session_workspace_cleanup_worker.start()
        if self.skill_upstream_worker is not None:
            await self.skill_upstream_worker.start()
        if self.change_source_poll_worker is not None:
            await self.change_source_poll_worker.start()
        if self.trigger_dispatch_worker is not None:
            await self.trigger_dispatch_worker.start()

    async def _stop_background_workers(self) -> None:
        if self.trigger_dispatch_worker is not None:
            await self.trigger_dispatch_worker.stop()
        if self.change_source_poll_worker is not None:
            await self.change_source_poll_worker.stop()
        self.task_scheduler.shutdown()
        await self.retention_worker.stop()
        await self.notification_delivery_worker.stop()
        await self.outbound_webhook_worker.stop()
        await self.connector_health_worker.stop()
        await self.analytics_worker.stop()
        if self._knowledge_projection_started:
            await self.knowledge_projection_worker.stop()
            self._knowledge_projection_started = False
        if self._source_sync_scheduler_started and self.knowledge_source_sync_scheduler is not None:
            await self.knowledge_source_sync_scheduler.stop()
            self._source_sync_scheduler_started = False
        for worker in self._scheduled_workers():
            if worker is not None:
                await worker.stop()
        if self.problem_alert_worker is not None:
            await self.problem_alert_worker.stop()
        await self.secret_expiry_worker.stop()
        await self.session_workspace_cleanup_worker.stop()
        if self.skill_upstream_worker is not None:
            await self.skill_upstream_worker.stop()


def build_platform_runtime(async_session_factory: object, *,
                           review_checks: ReviewChecksFactory | None = None) -> PlatformRuntime:
    configure_persistent_process_runtime(async_session_factory)
    configure_durable_process_runtime(async_session_factory)
    return PlatformRuntime(
        async_session_factory=async_session_factory,
        task_scheduler=TaskScheduler(analyze_after_intake=auto_analyze_after_sync),
        retention_worker=RetentionWorker(async_session_factory),
        notification_delivery_worker=NotificationDeliveryWorker(async_session_factory),
        outbound_webhook_worker=OutboundWebhookWorker(async_session_factory,
                                                      process_callbacks=process_invocation_callbacks),
        connector_health_worker=ConnectorHealthWorker(async_session_factory,
                                                      run_connection_test=run_connector_connection_test,
                                                      refresh_databases=refresh_due_database_health),
        analytics_worker=AnalyticsWorker(async_session_factory),
        knowledge_projection_worker=KnowledgeProjectionWorker(async_session_factory),
        worker_monitor_worker=WorkerMonitorWorker(async_session_factory),
        worker_agenda_worker=WorkerAgendaWorker(async_session_factory),
        worker_report_worker=WorkerReportWorker(async_session_factory),
        worker_pool_worker=WorkerPoolAutoscaler(async_session_factory),
        sla_monitor_worker=SLAMonitorWorker(async_session_factory),
        problem_alert_worker=ProblemAlertWorker(async_session_factory, stalled_pool=sweep_stalled_pool),
        secret_expiry_worker=SecretExpiryWorker(async_session_factory),
        skill_upstream_worker=SkillUpstreamWorker(async_session_factory),
        session_workspace_cleanup_worker=SessionWorkspaceCleanupWorker(async_session_factory),
        runtime_ownership_worker=RuntimeOwnershipWorker(async_session_factory, settle=settle_interrupted_turns),
        knowledge_source_sync_scheduler=KnowledgeSourceSyncScheduler(async_session_factory),
        change_source_poll_worker=ChangeSourcePollWorker(
            async_session_factory, intake_task_types=sync_task_types,
            fetchers=change_fetchers()),
        trigger_dispatch_worker=TriggerDispatchWorker(async_session_factory),
        stale_approval_expiry_worker=StaleApprovalExpiryWorker(async_session_factory),
        knowledge_retention_reconcile_worker=KnowledgeRetentionReconcileWorker(async_session_factory),
        workflow_run_sweep_worker=WorkflowRunSweepWorker(async_session_factory, purge_transcripts=purge_transcripts),
        workflow_run_watch_worker=WatchPollWorker(async_session_factory),
        pull_request_refresh_worker=PullRequestRefreshWorker(async_session_factory, read_host=read_pull_request_host),
        workflow_run_review_worker=ReviewWorker(async_session_factory, proposal_steps=(draft_due, prove_due),
                                               review_checks=with_integrations(review_checks)),
        pr_review_sync_worker=PrReviewSyncWorker(async_session_factory),
        channel_reconciler=ChannelReconciler(async_session_factory),
        remote_stop_watcher=RemoteTurnStopWatcher(async_session_factory),
        mobile_push_sweeper=MobilePushSweeper(async_session_factory),
    )
