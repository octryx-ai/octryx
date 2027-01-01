import type { SchedulerStatusCheck } from "./useSchedulerStatusCheck";
import type { WorkerStatusView } from "./workerApplicationModel";
import { formatClock } from "../../../features/format/dateTime";
import { useLocale } from "../../../i18n/index";
import { schedulerWords } from "./schedulerText";

// Worker registration status of one scheduler row. Shown next to, not instead of,
// the configured active/paused switch.
export function SchedulerWorkerStatus({ view }: { view: WorkerStatusView }) {
  const words = schedulerWords(useLocale());
  return (
    <div
      className={`admin-scheduler__worker admin-scheduler__worker--${view.tone}`}
    >
      <strong>{view.label}</strong>
      {view.nextRun ? <span>{words.workerNextRun}{view.nextRun}</span> : null}
      <div className="admin-scheduler__worker-detail">{view.detail}</div>
    </div>
  );
}

type SchedulerStatusCheckBarProps = {
  status: SchedulerStatusCheck;
  onCheck: () => void;
};

// The explicit "Check worker status" control: one request per click, no polling.
export function SchedulerStatusCheckBar({
  status,
  onCheck,
}: SchedulerStatusCheckBarProps) {
  const words = schedulerWords(useLocale());
  return (
    <div className="admin-scheduler__check" aria-live="polite">
      <button
        type="button"
        className="admin-panel__action-btn"
        onClick={onCheck}
        disabled={status.checking}
      >
        {status.checking ? words.checking : words.check}
      </button>
      {/* The as-of time only; what the status means is in the page help (help/admin/schedulers.md). */}
      {status.checkedAt ? (
        <span className="admin-panel__hint">
          {words.checked}{formatClock(status.checkedAt)}
        </span>
      ) : null}
      {status.error ? (
        <div className="admin-panel__form-error">
          {words.checkFailedBefore}{status.error}{words.checkFailedAfter}
        </div>
      ) : null}
    </div>
  );
}
