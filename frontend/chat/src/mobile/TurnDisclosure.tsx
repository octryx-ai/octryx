// The secondary choices of a message, folded into one line that says what is chosen. The fields stay mounted while
// folded: they also correct a choice the person's role does not allow.

import type { ReactNode } from "react";
import { Icon } from "./icons";

export function TurnDisclosure({ label, summary, warn = false, children }: {
  label: string;
  summary: string;
  warn?: boolean;
  children: ReactNode;
}) {
  return (
    <details className="m-turn" data-testid="m-turn-disclosure">
      <summary>
        <span className="m-turn-label">{label}</span>
        <span className={`m-turn-summary${warn ? " m-turn-warn" : ""}`} data-testid="m-turn-summary">{summary}</span>
        <Icon name="chevronDown" size={18} />
      </summary>
      {children}
    </details>
  );
}
