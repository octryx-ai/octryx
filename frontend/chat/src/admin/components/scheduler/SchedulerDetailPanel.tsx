import { SidePanel } from "../../../layout/SidePanel";
import { StatusLabel } from "../../../layout/StatusLabel";
import { ActionMenu, type ActionMenuItem } from "../../../features/workflowSurfaces/ActionMenu";
import { AdminDetailFacts } from "../../../features/navigation/AdminDetailFacts";
import { useLocale } from "../../../i18n/index";
import { schedulerWords } from "./schedulerText";
import { SchedulerWorkerStatus } from "./SchedulerWorkerStatus";
import type { WorkerStatusView } from "./workerApplicationModel";
import type { PanelScheduler } from "../taskTypes";
import { lastRunLine, nextRunLine, schedulerState, startsLine, toggleLabel } from "./schedulerRowWords";

function SchedulerFacts({ scheduler, worker }: { scheduler: PanelScheduler; worker: WorkerStatusView }) {
  const locale = useLocale();
  const words = schedulerWords(locale);
  const state = schedulerState(scheduler, worker, locale);
  return (
    <AdminDetailFacts
      testId="scheduler-facts"
      facts={[
        { label: words.state, value: <StatusLabel label={state.label} tone={state.tone} /> },
        { label: words.description, value: scheduler.description },
        { label: words.starts, value: startsLine(scheduler, locale) },
        { label: words.runs, value: scheduler.schedule_words || scheduler.cron_expression },
        { label: words.nextRun, value: nextRunLine(scheduler, worker, locale) },
        { label: words.lastRun, value: lastRunLine(scheduler, locale) },
        { label: words.worker, value: <SchedulerWorkerStatus view={worker} /> },
        {
          label: words.managedIn,
          value: scheduler.read_only
            ? scheduler.managed_by_work
              ? words.intake
              : words.ownSchedule
            : "",
        },
      ]}
    />
  );
}

// The side panel of one scheduler: its facts, the worker status with its reason, and the actions (Edit primary,
// Pause or Resume, Delete in the ⋯ menu of the panel header). Rows owned elsewhere are not edited here; they still
// pause, resume and delete.
export function SchedulerDetailPanel({
  scheduler,
  worker,
  onClose,
  onEdit,
  onToggle,
  menuItems,
}: {
  scheduler: PanelScheduler;
  worker: WorkerStatusView;
  onClose: () => void;
  onEdit: () => void;
  onToggle: () => void;
  menuItems: ActionMenuItem[];
}) {
  const locale = useLocale();
  const words = schedulerWords(locale);
  return (
    <SidePanel
      title={scheduler.name}
      subtitle={words.scheduler}
      onClose={onClose}
      testId="scheduler-detail-panel"
      // Delete sits in the ⋯ menu at the top: a menu in the footer would open below the screen.
      headerActions={<ActionMenu row={{ objectName: scheduler.name }} items={menuItems} />}
      footer={
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onToggle} data-testid="scheduler-panel-toggle">
            {toggleLabel(scheduler, locale)}
          </button>
          {scheduler.read_only ? null : (
            <button
              type="button"
              className="admin-panel__action-btn admin-panel__action-btn--primary"
              onClick={onEdit}
            >
              {words.edit}
            </button>
          )}
        </>
      }
    >
      <SchedulerFacts scheduler={scheduler} worker={worker} />
    </SidePanel>
  );
}
