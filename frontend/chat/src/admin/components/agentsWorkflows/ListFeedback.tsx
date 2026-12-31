// What a list says about itself: which filters narrow it (with one reset), and that it could not be loaded.
import type { MouseEvent } from "react";

import { text as localized, useLocale } from "../../../i18n/index";

type ActiveFiltersProps = { shown: number; total: number; noun: string; labels: string[]; onReset: () => void };

export function ActiveFilters({ shown, total, noun, labels, onReset }: ActiveFiltersProps) {
  const locale = useLocale();
  if (!labels.length) return null;
  // The button goes away with the filters, so the keyboard continues at the page's first filter.
  const reset = (event: MouseEvent<HTMLButtonElement>) => {
    event.currentTarget?.closest(".aw-page, .tool-catalog")?.querySelector<HTMLElement>("input, select")?.focus();
    onReset();
  };
  return (
    <div className="aw-active-filters" data-testid="active-filters">
      <span role="status">{`${shown} ${localized(locale, "of", "von")} ${total} ${noun} · ${labels.join(" · ")}`}</span>
      <button type="button" className="admin-panel__action-btn" onClick={reset}>
        {localized(locale, "Reset filters", "Filter zurücksetzen")}
      </button>
    </div>
  );
}

type LoadProblemProps = { text: string; onReload: () => void; busy?: boolean; testId?: string };

export function LoadProblem({ text, onReload, busy = false, testId = "load-problem" }: LoadProblemProps) {
  const locale = useLocale();
  return (
    <div className="aw-load-problem" role="alert" data-testid={testId}>
      <span>{text}</span>
      <button type="button" className="admin-panel__action-btn" aria-disabled={busy} onClick={() => { if (!busy) onReload(); }}>
        {localized(locale, "Reload", "Neu laden")}
      </button>
    </div>
  );
}
