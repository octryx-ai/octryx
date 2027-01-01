import type { MouseEvent } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import type { GateIssue } from "./commandSafetyModel";

function focusField(event: MouseEvent<HTMLButtonElement>, field: string) {
  event.currentTarget.closest(".sk-page")?.querySelector<HTMLElement>(`[data-testid="${field}"]`)?.focus();
}

// Why the gate cannot be saved; each line leads to the control that settles it, on the page or in the drawer.
export function GateProblems({ issues }: { issues: GateIssue[] }) {
  const locale = useLocale();
  if (!issues.length) return null;
  const goTo = t(locale, "Go to the field", "Zum Feld");
  return (
    <ul className="sk-err" role="alert">
      {issues.map((issue) => (
        <li key={issue.text}>
          {issue.text}{" "}
          <button type="button" className="sk-link" data-testid="gate-problem" aria-label={`${goTo}: ${issue.text}`}
            onClick={(event) => focusField(event, issue.field)}>{goTo}</button>
        </li>
      ))}
    </ul>
  );
}
