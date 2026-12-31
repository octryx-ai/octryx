import { useState } from "react";

import { text, useLocale } from "../../../i18n/index";

// A seat Workspace's analysis (follow-up): the server never starts it; the user runs the command in a terminal,
// in their own Claude subscription (`octryx-claude analyze <KEY>`). Shown instead of the start button.
export function AnalysisSeatCommand({ command }: { command: string }) {
  const locale = useLocale();
  const [copied, setCopied] = useState<"ok" | "failed" | null>(null);
  const copy = async () => {
    try {
      const clipboard = (globalThis as { navigator?: { clipboard?: { writeText?: (text: string) => Promise<void> } } }).navigator?.clipboard;
      if (!clipboard?.writeText) throw new Error("no clipboard");
      await clipboard.writeText(command);
      setCopied("ok");
    } catch {
      setCopied("failed");
    }
  };
  return (
    <div className="work-analysis__seat" data-testid="analysis-seat">
      <span className="work-detail__empty">
        {text(locale, "This Workspace analyses in your own seat session. Run this in a terminal:",
          "Dieser Workspace analysiert in der eigenen Seat-Sitzung. Diesen Befehl in einem Terminal ausführen:")}
      </span>
      <code className="work-analysis__command" data-testid="analysis-seat-command">{command}</code>
      <button type="button" className="work-area__button" onClick={() => void copy()} data-testid="analysis-seat-copy">
        {copied === "ok" ? text(locale, "Copied", "Kopiert") : text(locale, "Copy", "Kopieren")}
      </button>
      {copied === "failed" ? (
        <span className="work-detail__empty" role="status">
          {text(locale, "Copying is not available here: select the command instead.", "Kopieren ist hier nicht möglich: bitte den Befehl markieren.")}
        </span>
      ) : null}
    </div>
  );
}
