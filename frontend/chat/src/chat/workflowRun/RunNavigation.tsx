import { runReturnHref } from "./runReturnAddress";
import type { WorkflowRun } from "../../features/workflowRun/workflowRunTypes";

type RunNavigationProps = {
  run: Pick<WorkflowRun, "id" | "project_id" | "work_item">;
  store: Pick<Storage, "getItem"> | null;
};

export function RunNavigation({ run, store }: RunNavigationProps) {
  return (
    <nav className="run-nav" aria-label="Run navigation" data-testid="workflow-run-navigation">
      <a className="ds-link-button" href={runReturnHref(store, run)}>‹ Runs</a>
      {run.work_item?.id ? (
        <a className="ds-link-button" href={`/chat?area=work&work_item_id=${encodeURIComponent(run.work_item.id)}`}>
          {`Work item ${run.work_item.key}`}
        </a>
      ) : null}
    </nav>
  );
}
