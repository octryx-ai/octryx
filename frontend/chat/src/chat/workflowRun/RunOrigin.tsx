import { TimeText } from "../../features/format/TimeText";
import { text, useLocale } from "../../i18n/index";
import type { WorkflowRun } from "../../features/workflowRun/workflowRunTypes";
import type { RunEvent } from "./runHistoryModel";

// The server reports a trigger only for test alerts; any other run says that it is not reported.
export function RunOrigin({ run, events }: { run: Pick<WorkflowRun, "test_alert">; events: RunEvent[] | null }) {
  const locale = useLocale();
  const startedAt = events?.find((event) => event.kind === "run_started")?.created_at;
  if (!startedAt && !run.test_alert) return null;
  return (
    <>
      {startedAt ? <span data-testid="workflow-run-started">{text(locale, "Started ", "Gestartet: ")}<TimeText value={startedAt} mode="dateTime" /></span> : null}
      <span data-testid="workflow-run-trigger">
        {run.test_alert ? text(locale, "Trigger: test alert", "Auslöser: Testalarm") : text(locale, "Trigger not reported", "Auslöser nicht gemeldet")}
      </span>
    </>
  );
}
