import { useState } from "react";

import "./writePlanCard.css";
import type { ApprovalSummary } from "../../chatDecisionTypes";
import { text, useLocale, type Locale } from "../../i18n/index";
import { StatusLabel } from "../../layout/StatusLabel";
import type { ApprovalDecisionKind } from "./approvalCardActions";
import { RedactedText } from "../redaction/RedactedText";
import {
  countLabel,
  writePlanNote,
  writePlanResult,
  writePlanView,
  type WritePlanScopeGroup,
  type WritePlanView,
  type WritePlanWrite,
} from "./writePlanView";

// A chat's write plan: the scope first, every intended write with its fields in
// full, then one Reject and one Approve. Confirmed once, everything inside the scope runs without asking again.
// There is no "Always" and no per-call exception.
export function WritePlanScope({ groups }: { groups: WritePlanScopeGroup[] }) {
  const locale = useLocale();
  if (!groups.length) return null;
  return (
    <dl className="write-plan__scope" aria-label={text(locale, "Scope of the plan", "Umfang des Plans")}>
      {groups.map((group) => (
        <div key={group.key} className="write-plan__scope-group">
          <dt>{group.label}</dt>
          <dd>
            {group.chips.map((chip) => (
              <span key={`${chip.kind}-${chip.value}`} className="write-plan__chip" title={chip.text}>
                {chip.text}
              </span>
            ))}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function WritePlanWriteBody({ write }: { write: WritePlanWrite }) {
  const locale = useLocale();
  return (
    <div className="write-plan__write-body">
      {write.summary ? <p className="write-plan__write-summary"><RedactedText value={write.summary} /></p> : null}
      {write.fields.length ? (
        <dl className="write-plan__fields" aria-label={text(locale, "Fields to write", "Zu schreibende Felder")}>
          {write.fields.map((field, index) => (
            <div key={`${field.key}-${index}`} className="write-plan__field">
              <dt>{field.label}</dt>
              <dd><RedactedText value={field.value} /></dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="write-plan__muted">{text(locale, "The fields follow from the writes before it.", "Die Felder ergeben sich aus den vorherigen Schreibvorgängen.")}</p>
      )}
      {write.details.length ? (
        <ul className="write-plan__details" aria-label={text(locale, "Preview", "Vorschau")}>
          {write.details.map((line, index) => (
            <li key={`${line}-${index}`}><RedactedText value={line} /></li>
          ))}
        </ul>
      ) : null}
      {write.before ? (
        <div className="write-plan__change">
          <span className="write-plan__change-label">{text(locale, "Before", "Vorher")}</span>
          <pre><RedactedText value={write.before} /></pre>
        </div>
      ) : null}
      {write.after ? (
        <div className="write-plan__change">
          <span className="write-plan__change-label">{text(locale, "After", "Nachher")}</span>
          <pre><RedactedText value={write.after} /></pre>
        </div>
      ) : null}
    </div>
  );
}

function WriteRow({
  write,
  number,
  open,
  onToggle,
}: {
  write: WritePlanWrite;
  number: number;
  open: boolean;
  onToggle: (open: boolean) => void;
}) {
  const locale = useLocale();
  return (
    <li className="write-plan__write">
      <details open={open} onToggle={(event) => onToggle((event.currentTarget as HTMLDetailsElement).open)}>
        <summary className="write-plan__write-head">
          <span className="write-plan__write-number" aria-hidden="true">
            {number}
          </span>
          <span className="write-plan__write-text">
            <span className="write-plan__write-action">
              {write.action}
              {write.subject ? <span className="write-plan__write-subject"> · {write.subject}</span> : null}
            </span>
            <span className="write-plan__write-meta">
              {[write.connection ? `${text(locale, "via", "über")} ${write.connection}` : "", write.why].filter(Boolean).join(" · ")}
            </span>
          </span>
        </summary>
        <WritePlanWriteBody write={write} />
      </details>
    </li>
  );
}

export function WriteList({ writes, startOpen }: { writes: WritePlanWrite[]; startOpen: boolean }) {
  const locale = useLocale();
  const title = text(locale, "Writes", "Schreibvorgänge");
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const isOpen = (write: WritePlanWrite) => open[write.key] ?? startOpen;
  const allOpen = writes.every(isOpen);
  return (
    <section className="write-plan__writes" aria-label={title}>
      <div className="write-plan__section-head">
        <span className="write-plan__section-label">{title}</span>
        {writes.length > 1 ? (
          <button
            type="button"
            className="ds-btn ds-btn--ghost ds-btn--sm"
            onClick={() => setOpen(Object.fromEntries(writes.map((write) => [write.key, !allOpen])))}
          >
            {allOpen ? text(locale, "Collapse all", "Alle einklappen") : text(locale, "Expand all", "Alle ausklappen")}
          </button>
        ) : null}
      </div>
      <ol className="write-plan__list">
        {writes.map((write, index) => (
          <WriteRow
            key={write.key}
            write={write}
            number={index + 1}
            open={isOpen(write)}
            onToggle={(next) => setOpen((current) => (current[write.key] === next ? current : { ...current, [write.key]: next }))}
          />
        ))}
      </ol>
    </section>
  );
}

// The caller's view carries English labels; another language reads the same stored plan again.
function planInLocale(approval: ApprovalSummary, view: WritePlanView, locale: Locale): WritePlanView {
  if (locale === "en") return view;
  return writePlanView(approval.changePreview?.preview as Record<string, unknown> | null | undefined, locale) ?? view;
}

export function WritePlanCard({
  approval,
  view: servedView,
  onDecision,
  actionsDisabled = false,
  currentUserId,
}: {
  approval: ApprovalSummary;
  view: WritePlanView;
  currentUserId?: string | null;
  onDecision: (approval: ApprovalSummary, decision: ApprovalDecisionKind) => void;
  actionsDisabled?: boolean;
}) {
  const locale = useLocale();
  const view = planInLocale(approval, servedView, locale);
  const status = String(approval.status || "pending").toLowerCase();
  const result = writePlanResult(status, view, {
    approvedBy: approval.approvedBy,
    approvedByName: approval.approvedByName,
    currentUserId,
  }, locale);
  if (result) return <DecidedWritePlan view={view} status={status} label={result.label} />;
  return (
    <article className="message-row message-row--approval">
      <section className="write-plan write-plan--pending" aria-label={view.heading} data-testid="write-plan" data-status={status}>
        <header className="write-plan__head">
          <div className="write-plan__heading">
            <h3 className="write-plan__title">{view.heading}</h3>
            {view.request ? (
              <p className="write-plan__request" title={view.request}>
                {view.request}
              </p>
            ) : null}
          </div>
          <StatusLabel label={view.countLabel} tone="attention" testId="write-plan-count" />
        </header>
        <WritePlanScope groups={view.scope} />
        <WriteList writes={view.writes} startOpen={!view.many} />
        {view.confirmed.length ? (
          <details className="write-plan__confirmed">
            <summary>{text(locale, "Already confirmed", "Bereits bestätigt")} · {countLabel(view.confirmed.length, locale)}</summary>
            <ol className="write-plan__list">
              {view.confirmed.map((write, index) => (
                <WriteRow key={write.key} write={write} number={index + 1} open={false} onToggle={() => undefined} />
              ))}
            </ol>
          </details>
        ) : null}
        <footer className="write-plan__foot">
          <span className="write-plan__note">{writePlanNote(locale)}</span>
          <WritePlanActions disabled={actionsDisabled} onDecide={(decision) => onDecision(approval, decision)} />
        </footer>
      </section>
    </article>
  );
}

function DecidedWritePlan({ view, status, label }: { view: WritePlanView; status: string; label: string }) {
  return (
    <article className="message-row message-row--approval">
      <details className="write-plan write-plan--done" data-testid="write-plan" data-status={status}>
        <summary className="write-plan__result">
          <span>{label}</span>
          {view.request ? <span className="write-plan__result-request">{view.request}</span> : null}
        </summary>
        <div className="write-plan__done-body">
          <WritePlanScope groups={view.scope} />
          <WriteList writes={view.writes} startOpen={false} />
        </div>
      </details>
    </article>
  );
}

function WritePlanActions({ disabled, onDecide }: {
  disabled: boolean; onDecide: (decision: ApprovalDecisionKind) => void;
}) {
  const locale = useLocale();
  return (
    <div className="write-plan__actions">
      <button type="button" className="ds-btn" disabled={disabled} onClick={() => onDecide("reject")}>
        {text(locale, "Reject", "Ablehnen")}
      </button>
      <button type="button" className="ds-btn ds-btn--primary" disabled={disabled} onClick={() => onDecide("approve")}>
        {text(locale, "Approve", "Genehmigen")}
      </button>
    </div>
  );
}
