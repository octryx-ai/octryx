// What a Workflows page says about itself: the filters that narrow it, and a failed load with its Reload.
import type { MouseEvent } from "react";

import { useLocale } from "../../../../i18n/index";
import { workflowProblemText, type WorkflowProblem } from "./workflowProblems";
import { workflowWords } from "./workflowsText";

type FilterSummaryProps = { summary: string; labels: string[]; onReset: () => void };

export function FilterSummary({ summary, labels, onReset }: FilterSummaryProps) {
  const words = workflowWords(useLocale());
  if (!labels.length) return null;
  // The button goes away with the filters, so the keyboard continues at the page's first filter.
  const reset = (event: MouseEvent<HTMLButtonElement>) => {
    event.currentTarget?.closest(".aw-page")?.querySelector<HTMLElement>("input, select")?.focus();
    onReset();
  };
  return (
    <div className="aw-active-filters" data-testid="active-filters">
      <span role="status">{[summary, ...labels].join(" · ")}</span>
      <button type="button" className="admin-panel__action-btn" onClick={reset}>{words.resetFilters}</button>
    </div>
  );
}

type LoadFailureProps = { problem: WorkflowProblem; busy: boolean; onReload: () => void };

export function LoadFailure({ problem, busy, onReload }: LoadFailureProps) {
  const locale = useLocale();
  return (
    <div className="aw-load-problem" role="alert" data-testid="load-problem">
      <span>{workflowProblemText(locale, problem)}</span>
      <button type="button" className="admin-panel__action-btn" aria-disabled={busy} onClick={() => { if (!busy) onReload(); }}>
        {workflowWords(locale).reload}
      </button>
    </div>
  );
}
