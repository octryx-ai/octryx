import { useEffect, useRef } from "react";

import { text, useLocale } from "../../i18n/index";
import type { WorkItem } from "./workItemTypes";

export type RunSummary = {
  workflow: string;
  location: string;
  repository: string;
  branch: string;
  model: string;
};

/** What "Start run" would do, in the person's own choices; only its button starts the run. */
export function WorkItemRunConfirm({ item, summary, busy, onConfirm, onCancel }: {
  item: WorkItem; summary: RunSummary; busy: boolean; onConfirm: () => void; onCancel: () => void;
}) {
  const locale = useLocale();
  const group = useRef<HTMLDivElement | null>(null);
  // The group takes the focus, not its button: a held Enter on "Start run" must not confirm by itself.
  useEffect(() => { group.current?.focus?.(); }, []);
  const facts = [
    [text(locale, "Workflow", "Workflow"), summary.workflow],
    [text(locale, "Work item", "Vorgang"), `${item.source_key} · ${item.title}`],
    [text(locale, "Runs on", "Läuft auf"), summary.location],
    [text(locale, "Repository", "Repository"), summary.repository],
    [text(locale, "Branch", "Branch"), summary.branch],
    [text(locale, "Model", "Modell"), summary.model],
  ].filter(([, value]) => value.trim());
  return (
    <div className="work-detail__confirm" role="group" ref={group} tabIndex={-1} data-testid="work-run-confirm"
      aria-label={text(locale, "Confirm the run", "Lauf bestätigen")}>
      <p className="work-detail__confirm-title">{text(locale, "Start this run?", "Diesen Lauf starten?")}</p>
      <dl className="work-detail__facts">
        {facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
      <p>
        {text(locale, "An agent starts working on this item, and its chat opens. Steps that need a decision still ask first.",
          "Ein Agent beginnt mit diesem Vorgang, und der zugehörige Chat öffnet sich. Schritte, die eine Entscheidung brauchen, fragen weiterhin zuerst nach.")}
      </p>
      <div className="work-detail__confirm-actions">
        <button type="button" className="work-area__button work-area__button--primary" disabled={busy}
          onClick={onConfirm} data-testid="work-run-confirm-start">
          {busy ? text(locale, "Starting…", "Wird gestartet…") : text(locale, "Confirm and start", "Bestätigen und starten")}
        </button>
        <button type="button" className="work-area__button" disabled={busy} onClick={onCancel} data-testid="work-run-confirm-cancel">
          {text(locale, "Back", "Zurück")}
        </button>
      </div>
    </div>
  );
}
